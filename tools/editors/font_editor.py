"""Bitmap font editor for custom .fnt files"""

import pygame
import sys
import numpy as np
from collections import OrderedDict
from typing import Optional, Tuple, List, Dict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, BitmapFontFormat, VGAPalette


class FontEditor:
    """Editor for bitmap fonts with variable-width glyphs"""

    # Layout constants
    FONT_LIST_X = 30
    FONT_LIST_Y = 160
    FONT_LIST_W = 200
    FONT_LIST_ROW_H = 30
    FONT_LIST_VISIBLE = 16

    CANVAS_X = 260
    CANVAS_Y = 160

    TOOLBAR_X = 880
    TOOLBAR_Y = 160

    MINI_PAL_SWATCH = 22
    MINI_PAL_SPACING = 1
    MINI_PAL_COLS = 16
    MINI_PAL_ROWS = 16
    MINI_PAL_X = 1050
    MINI_PAL_Y = 160

    CHAR_GRID_X = 260
    CHAR_GRID_Y = 620
    CHAR_GRID_COLS = 16
    CHAR_CELL_SIZE = 36

    PREVIEW_X = 260
    PREVIEW_Y = 880
    PREVIEW_MAX_CHARS = 100

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)
    COLOR_PANEL_BG = (30, 30, 35)

    # Drawing tools
    TOOL_PENCIL = 0
    TOOL_FILL = 1
    TOOL_EYEDROPPER = 2
    TOOL_ERASER = 3
    TOOLS = ['Pencil', 'Fill', 'Eyedrop', 'Eraser']

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        self.palette = palette
        self.width = width
        self.height = height

        # Font data
        self.fonts: List[Dict] = []
        self.current_font = 0
        self.current_codepoint = 65  # 'A'
        self.font_scroll = 0

        # Canvas (recreated per glyph)
        self.canvas = DrawingCanvas(8, 8, zoom=16)

        # Drawing state
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1

        # Char grid scroll
        self.char_grid_scroll = 0

        # Font list rename state
        self.renaming_font = -1
        self.rename_text = ""
        self.rename_cursor = 0

        # New font dialog state
        self.show_new_font_dialog = False
        self.new_font_name = "font"
        self.new_font_height = 8
        self.new_font_width = 8
        self.dialog_field_active = 0  # 0=name, 1=height, 2=width
        self.dialog_cursor = 4

        # Add glyph dialog
        self.show_add_glyph_dialog = False
        self.add_glyph_text = ""
        self.add_glyph_cursor = 0

        # Preview text
        self.preview_text = "Hello World! 0123456789"
        self.preview_editing = False
        self.preview_cursor = len(self.preview_text)

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)
        self.font_title = pygame.font.Font(None, 26)

        # Dirty flag
        self.dirty = False

    # ── Font data access ──────────────────────────────────────

    def _current_font_data(self) -> Optional[Dict]:
        if 0 <= self.current_font < len(self.fonts):
            return self.fonts[self.current_font]
        return None

    def _current_glyph(self) -> Optional[np.ndarray]:
        f = self._current_font_data()
        if f and self.current_codepoint in f['glyphs']:
            return f['glyphs'][self.current_codepoint]
        return None

    def _calc_zoom(self, glyph_h: int, glyph_w: int) -> int:
        """Calculate zoom to fit canvas in available space (~450px)"""
        max_px = 450
        return max(2, min(max_px // max(glyph_w, glyph_h), 32))

    def _sync_canvas_to_glyph(self):
        """Load current glyph into canvas"""
        f = self._current_font_data()
        if not f:
            self.canvas = DrawingCanvas(8, 8, zoom=16)
            return

        glyph = self._current_glyph()
        if glyph is not None:
            gh, gw = glyph.shape
        else:
            gh = f['glyph_height']
            gw = f['default_width']

        zoom = self._calc_zoom(gh, gw)
        self.canvas = DrawingCanvas(gw, gh, zoom=zoom)
        if glyph is not None:
            self.canvas.load_data(glyph)

    def _sync_glyph_from_canvas(self):
        """Save canvas back to current glyph"""
        f = self._current_font_data()
        if f and self.current_codepoint in f['glyphs']:
            f['glyphs'][self.current_codepoint] = self.canvas.copy_data()

    # ── Font operations ───────────────────────────────────────

    def add_font(self, name: str, glyph_height: int = 8, default_width: int = 8):
        """Create a new font with ASCII 32-126 pre-populated"""
        existing = {f['name'] for f in self.fonts}
        base_name = name
        counter = 1
        while name in existing:
            name = f"{base_name}_{counter}"
            counter += 1

        glyphs = OrderedDict()
        for cp in range(32, 127):
            glyphs[cp] = np.zeros((glyph_height, default_width), dtype=np.uint8)

        self.fonts.append({
            'name': name,
            'glyph_height': glyph_height,
            'default_width': default_width,
            'line_spacing': 1,
            'flags': 0,
            'glyphs': glyphs,
        })
        self.current_font = len(self.fonts) - 1
        self.current_codepoint = 65
        self._sync_canvas_to_glyph()
        self.dirty = True
        print(f"✓ New font: {name} (h={glyph_height}, w={default_width})")

    def delete_font(self):
        if len(self.fonts) <= 0:
            return
        name = self.fonts[self.current_font]['name']
        self.fonts.pop(self.current_font)
        if self.current_font >= len(self.fonts):
            self.current_font = max(0, len(self.fonts) - 1)
        if self.fonts:
            self.current_codepoint = next(iter(self.fonts[self.current_font]['glyphs']), 65)
            self._sync_canvas_to_glyph()
        self.dirty = True
        print(f"✓ Deleted font: {name}")

    def duplicate_font(self):
        f = self._current_font_data()
        if not f:
            return
        new_glyphs = OrderedDict()
        for cp, glyph in f['glyphs'].items():
            new_glyphs[cp] = glyph.copy()
        self.fonts.append({
            'name': f['name'] + '_copy',
            'glyph_height': f['glyph_height'],
            'default_width': f['default_width'],
            'line_spacing': f['line_spacing'],
            'flags': f['flags'],
            'glyphs': new_glyphs,
        })
        self.current_font = len(self.fonts) - 1
        self._sync_canvas_to_glyph()
        self.dirty = True
        print(f"✓ Duplicated font: {f['name']}")

    def select_font(self, idx: int):
        if not (0 <= idx < len(self.fonts)):
            return
        self._sync_glyph_from_canvas()
        self.current_font = idx
        f = self._current_font_data()
        if f and f['glyphs']:
            if self.current_codepoint not in f['glyphs']:
                self.current_codepoint = next(iter(f['glyphs']))
        self._sync_canvas_to_glyph()
        self.char_grid_scroll = 0

    def rename_font(self, new_name: str):
        f = self._current_font_data()
        if f and new_name.strip():
            f['name'] = new_name.strip()
            self.dirty = True

    # ── Glyph operations ──────────────────────────────────────

    def select_glyph(self, codepoint: int):
        f = self._current_font_data()
        if not f or codepoint not in f['glyphs']:
            return
        self._sync_glyph_from_canvas()
        self.current_codepoint = codepoint
        self._sync_canvas_to_glyph()

    def add_glyph(self, char: str):
        """Add a new glyph for the given character"""
        f = self._current_font_data()
        if not f or not char:
            return
        cp = ord(char[0])
        if cp in f['glyphs']:
            return  # Already exists
        f['glyphs'][cp] = np.zeros((f['glyph_height'], f['default_width']), dtype=np.uint8)
        # Re-sort by codepoint
        f['glyphs'] = OrderedDict(sorted(f['glyphs'].items()))
        self.current_codepoint = cp
        self._sync_canvas_to_glyph()
        self.dirty = True

    def remove_glyph(self, codepoint: int):
        f = self._current_font_data()
        if not f or codepoint not in f['glyphs']:
            return
        del f['glyphs'][codepoint]
        if f['glyphs']:
            self.current_codepoint = next(iter(f['glyphs']))
        self._sync_canvas_to_glyph()
        self.dirty = True

    def set_glyph_width(self, new_width: int):
        """Resize current glyph width, preserving existing pixels"""
        f = self._current_font_data()
        if not f or self.current_codepoint not in f['glyphs']:
            return
        new_width = max(1, min(32, new_width))
        self._sync_glyph_from_canvas()
        old = f['glyphs'][self.current_codepoint]
        gh = f['glyph_height']
        new_glyph = np.zeros((gh, new_width), dtype=np.uint8)
        copy_w = min(old.shape[1], new_width)
        new_glyph[:, :copy_w] = old[:, :copy_w]
        f['glyphs'][self.current_codepoint] = new_glyph
        self._sync_canvas_to_glyph()
        self.dirty = True

    def shift_glyph(self, dx: int, dy: int):
        """Shift current glyph pixels by (dx, dy), wrapping around"""
        f = self._current_font_data()
        if not f or self.current_codepoint not in f['glyphs']:
            return
        self._sync_glyph_from_canvas()
        glyph = f['glyphs'][self.current_codepoint]
        f['glyphs'][self.current_codepoint] = np.roll(glyph, (dy, dx), axis=(0, 1))
        self._sync_canvas_to_glyph()
        self.dirty = True

    # ── Load / Save ─────────────────────────────────────────────

    def load_fonts(self, assets_path):
        """Load all .fnt files from assets directory"""
        assets_path = Path(assets_path)
        self.fonts.clear()
        fnt_files = sorted(assets_path.glob('*.fnt'))
        for fnt_file in fnt_files:
            data = BitmapFontFormat.load(str(fnt_file))
            if data:
                self.fonts.append({
                    'name': fnt_file.stem,
                    'glyph_height': data['glyph_height'],
                    'default_width': data['default_width'],
                    'line_spacing': data['line_spacing'],
                    'flags': data['flags'],
                    'glyphs': data['glyphs'],
                })

        if self.fonts:
            self.current_font = 0
            f = self.fonts[0]
            if f['glyphs']:
                self.current_codepoint = next(iter(f['glyphs']))
            self._sync_canvas_to_glyph()
            print(f"✓ Loaded {len(self.fonts)} font(s)")

    def save_all(self, assets_path) -> bool:
        """Save all fonts as .fnt files"""
        assets_path = Path(assets_path)
        self._sync_glyph_from_canvas()
        ok = True
        for font in self.fonts:
            filepath = str(assets_path / f"{font['name']}.fnt")
            if not BitmapFontFormat.save(
                filepath,
                font['glyph_height'],
                font['default_width'],
                font['glyphs'],
                font['line_spacing'],
                font['flags'],
            ):
                ok = False
        if ok:
            self.dirty = False
        return ok

    # ── Rendering ───────────────────────────────────────────────

    def render(self, surface: pygame.Surface, palette_colors: list) -> None:
        self._render_font_list(surface)
        if self.fonts:
            self._render_canvas(surface, palette_colors)
            self._render_toolbar(surface, palette_colors)
            self._render_mini_palette(surface, palette_colors)
            self._render_char_grid(surface, palette_colors)
            self._render_preview(surface, palette_colors)
        else:
            msg = self.font_title.render("Nessun font - clicca [+] per crearne uno", True, (150, 150, 150))
            surface.blit(msg, msg.get_rect(center=(640, 350)))

        if self.show_new_font_dialog:
            self._render_new_font_dialog(surface)
        if self.show_add_glyph_dialog:
            self._render_add_glyph_dialog(surface)

    def _render_font_list(self, surface: pygame.Surface):
        """Render font list panel on the left"""
        panel_h = self.FONT_LIST_VISIBLE * self.FONT_LIST_ROW_H + 60
        panel_rect = pygame.Rect(self.FONT_LIST_X - 5, self.FONT_LIST_Y - 25, self.FONT_LIST_W + 10, panel_h)
        pygame.draw.rect(surface, self.COLOR_PANEL_BG, panel_rect)
        pygame.draw.rect(surface, (80, 80, 80), panel_rect, 1)

        title = self.font_small.render("Fonts", True, self.COLOR_TEXT)
        surface.blit(title, (self.FONT_LIST_X, self.FONT_LIST_Y - 20))

        self._font_list_rects = []
        for i in range(self.FONT_LIST_VISIBLE):
            idx = self.font_scroll + i
            if idx >= len(self.fonts):
                break

            y = self.FONT_LIST_Y + i * self.FONT_LIST_ROW_H
            rect = pygame.Rect(self.FONT_LIST_X, y, self.FONT_LIST_W, self.FONT_LIST_ROW_H - 2)
            self._font_list_rects.append((rect, idx))

            if idx == self.current_font:
                bg = (60, 80, 120)
            else:
                bg = (45, 45, 50) if i % 2 == 0 else (40, 40, 45)
            pygame.draw.rect(surface, bg, rect)

            if idx == self.current_font:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 1)

            if idx == self.renaming_font:
                display = self.rename_text[:self.rename_cursor] + "|" + self.rename_text[self.rename_cursor:]
                text = self.font_label.render(display, True, (255, 255, 100))
            else:
                f = self.fonts[idx]
                label = f"{f['name']} ({len(f['glyphs'])}g)"
                text = self.font_label.render(label, True, (220, 220, 220))
            surface.blit(text, (rect.x + 5, rect.y + 5))

        # Buttons: [+] [x] [Dup]
        btn_y = self.FONT_LIST_Y + self.FONT_LIST_VISIBLE * self.FONT_LIST_ROW_H + 5
        btn_w = 45
        self.btn_font_add = pygame.Rect(self.FONT_LIST_X, btn_y, btn_w, 22)
        self.btn_font_del = pygame.Rect(self.FONT_LIST_X + btn_w + 5, btn_y, btn_w, 22)
        self.btn_font_dup = pygame.Rect(self.FONT_LIST_X + (btn_w + 5) * 2, btn_y, btn_w, 22)

        for btn, label, color in [
            (self.btn_font_add, "+", (60, 120, 60)),
            (self.btn_font_del, "x", (120, 60, 60)),
            (self.btn_font_dup, "Dup", (60, 80, 120)),
        ]:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list):
        """Render glyph editing canvas"""
        f = self._current_font_data()
        if not f:
            return

        # Title
        cp = self.current_codepoint
        char_repr = chr(cp) if 32 <= cp < 127 else f"U+{cp:04X}"
        glyph = self._current_glyph()
        gw = glyph.shape[1] if glyph is not None else f['default_width']
        title_str = f"Glyph: '{char_repr}' (cp={cp}, w={gw}, h={f['glyph_height']})"
        title = self.font_small.render(title_str, True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        zoom = self.canvas.zoom
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)
            grid_canvas = self.canvas.render_grid(canvas_surface, zoom, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

    def _render_toolbar(self, surface: pygame.Surface, palette_colors: list):
        """Render tool buttons and glyph width controls"""
        f = self._current_font_data()
        if not f:
            return

        tx = self.TOOLBAR_X
        ty = self.TOOLBAR_Y

        # Tools
        tools_text = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(tools_text, (tx, ty))

        self._tool_rects = []
        for i, tool_name in enumerate(self.TOOLS):
            y = ty + 20 + i * 30
            rect = pygame.Rect(tx, y, 100, 22)
            self._tool_rects.append(rect)

            if i == self.current_tool:
                pygame.draw.rect(surface, (100, 150, 255), rect)
                pygame.draw.rect(surface, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(surface, (60, 60, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)

            text = self.font_label.render(tool_name, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

        # Current color
        color_y = ty + 20 + len(self.TOOLS) * 30 + 10
        color_text = self.font_label.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(color_text, (tx, color_y))

        if self.current_color < len(self.palette.colors):
            color = self.palette.get_pygame_color(self.current_color)
            if color:
                cr = pygame.Rect(tx + 60, color_y, 20, 20)
                pygame.draw.rect(surface, color, cr)
                pygame.draw.rect(surface, (200, 200, 200), cr, 1)

        # Glyph width controls [W: - N +]
        wy = color_y + 35
        glyph = self._current_glyph()
        cur_w = glyph.shape[1] if glyph is not None else f['default_width']

        label = self.font_label.render("W:", True, self.COLOR_TEXT)
        surface.blit(label, (tx, wy))

        btn_sz = 22
        self.btn_w_minus = pygame.Rect(tx + 20, wy - 2, btn_sz, btn_sz)
        self.btn_w_plus = pygame.Rect(tx + 68, wy - 2, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_w_minus, "-"), (self.btn_w_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        wv = self.font_btn.render(str(cur_w), True, (255, 255, 255))
        surface.blit(wv, wv.get_rect(center=(tx + 52, wy + 8)))

        # Shift buttons (arrow cross layout)
        sy = wy + 32
        label = self.font_label.render("Shift:", True, self.COLOR_TEXT)
        surface.blit(label, (tx, sy))
        sy += 16
        bs = 22
        #     [^]
        # [<] [v] [>]
        self.btn_shift_up = pygame.Rect(tx + bs + 2, sy, bs, bs)
        self.btn_shift_left = pygame.Rect(tx, sy + bs + 2, bs, bs)
        self.btn_shift_down = pygame.Rect(tx + bs + 2, sy + bs + 2, bs, bs)
        self.btn_shift_right = pygame.Rect(tx + (bs + 2) * 2, sy + bs + 2, bs, bs)

        for btn, lbl in [
            (self.btn_shift_up, "^"),
            (self.btn_shift_left, "<"),
            (self.btn_shift_down, "v"),
            (self.btn_shift_right, ">"),
        ]:
            pygame.draw.rect(surface, (70, 90, 110), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # Remove glyph button
        ry = sy + (bs + 2) * 2 + 8
        self.btn_remove_glyph = pygame.Rect(tx, ry, 100, 22)
        pygame.draw.rect(surface, (120, 60, 60), self.btn_remove_glyph)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_remove_glyph, 1)
        t = self.font_label.render("Rimuovi glifo", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_remove_glyph.center))

    def _render_mini_palette(self, surface: pygame.Surface, palette_colors: list):
        """Render mini color palette"""
        title = self.font_label.render("Palette:", True, self.COLOR_TEXT)
        surface.blit(title, (self.MINI_PAL_X, self.MINI_PAL_Y - 15))

        grid_w = self.MINI_PAL_COLS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        bg_rect = pygame.Rect(self.MINI_PAL_X - 3, self.MINI_PAL_Y - 3, grid_w + 6, grid_h + 6)
        pygame.draw.rect(surface, (20, 20, 20), bg_rect)
        pygame.draw.rect(surface, (80, 80, 80), bg_rect, 1)

        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)

            if i < len(palette_colors):
                pygame.draw.rect(surface, palette_colors[i], (x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH))

            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_char_grid(self, surface: pygame.Surface, palette_colors: list):
        """Render character grid below canvas"""
        f = self._current_font_data()
        if not f:
            return

        codepoints = list(f['glyphs'].keys())
        total = len(codepoints)
        rows_total = (total + self.CHAR_GRID_COLS - 1) // self.CHAR_GRID_COLS
        visible_rows = 5
        max_scroll = max(0, rows_total - visible_rows)
        self.char_grid_scroll = min(self.char_grid_scroll, max_scroll)

        label = self.font_small.render(f"Caratteri ({total})", True, self.COLOR_TEXT)
        surface.blit(label, (self.CHAR_GRID_X, self.CHAR_GRID_Y - 18))

        # [+] button for adding glyphs
        self.btn_add_glyph = pygame.Rect(self.CHAR_GRID_X + 120, self.CHAR_GRID_Y - 20, 25, 18)
        pygame.draw.rect(surface, (60, 120, 60), self.btn_add_glyph)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_add_glyph, 1)
        t = self.font_label.render("+", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_add_glyph.center))

        # Grid background
        grid_w = self.CHAR_GRID_COLS * self.CHAR_CELL_SIZE
        grid_h = visible_rows * self.CHAR_CELL_SIZE
        pygame.draw.rect(surface, (25, 25, 30), (self.CHAR_GRID_X, self.CHAR_GRID_Y, grid_w, grid_h))

        self._char_grid_rects = []
        start_idx = self.char_grid_scroll * self.CHAR_GRID_COLS
        for row in range(visible_rows):
            for col in range(self.CHAR_GRID_COLS):
                idx = start_idx + row * self.CHAR_GRID_COLS + col
                if idx >= total:
                    break
                cp = codepoints[idx]
                x = self.CHAR_GRID_X + col * self.CHAR_CELL_SIZE
                y = self.CHAR_GRID_Y + row * self.CHAR_CELL_SIZE
                rect = pygame.Rect(x, y, self.CHAR_CELL_SIZE - 1, self.CHAR_CELL_SIZE - 1)
                self._char_grid_rects.append((rect, cp))

                # Background
                if cp == self.current_codepoint:
                    pygame.draw.rect(surface, (60, 80, 120), rect)
                    sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                    pygame.draw.rect(surface, sel_color, rect, 1)
                else:
                    pygame.draw.rect(surface, (35, 35, 40), rect)

                # Render glyph thumbnail
                glyph = f['glyphs'][cp]
                gh, gw = glyph.shape
                if gw > 0 and gh > 0:
                    # Create tiny thumbnail
                    thumb_size = self.CHAR_CELL_SIZE - 6
                    scale = min(thumb_size / gw, thumb_size / gh)
                    tw = max(1, int(gw * scale))
                    th = max(1, int(gh * scale))

                    thumb_surf = pygame.Surface((gw, gh))
                    for py in range(gh):
                        for px in range(gw):
                            ci = int(glyph[py, px])
                            if ci < len(palette_colors) and ci > 0:
                                thumb_surf.set_at((px, py), palette_colors[ci])
                            else:
                                thumb_surf.set_at((px, py), (20, 20, 25))
                    scaled = pygame.transform.scale(thumb_surf, (tw, th))
                    ox = x + (self.CHAR_CELL_SIZE - 1 - tw) // 2
                    oy = y + (self.CHAR_CELL_SIZE - 1 - th) // 2
                    surface.blit(scaled, (ox, oy))

        # Scroll hint
        if rows_total > visible_rows:
            hint = self.font_label.render(
                f"Riga {self.char_grid_scroll + 1}-{min(self.char_grid_scroll + visible_rows, rows_total)}/{rows_total} (scroll)",
                True, (100, 100, 100)
            )
            surface.blit(hint, (self.CHAR_GRID_X, self.CHAR_GRID_Y + grid_h + 2))

    def _render_preview(self, surface: pygame.Surface, palette_colors: list):
        """Render text preview at bottom"""
        f = self._current_font_data()
        if not f or not f['glyphs']:
            return

        py = self.PREVIEW_Y
        label = self.font_small.render("Anteprima:", True, self.COLOR_TEXT)
        surface.blit(label, (self.PREVIEW_X, py))

        # Editable text field
        field_rect = pygame.Rect(self.PREVIEW_X + 80, py - 2, 400, 20)
        self._preview_field_rect = field_rect
        field_color = (60, 60, 80) if self.preview_editing else (50, 50, 50)
        pygame.draw.rect(surface, field_color, field_rect)
        border_color = (100, 150, 255) if self.preview_editing else (80, 80, 80)
        pygame.draw.rect(surface, border_color, field_rect, 1)

        display_text = self.preview_text
        if self.preview_editing:
            display_text = self.preview_text[:self.preview_cursor] + "|" + self.preview_text[self.preview_cursor:]
        text_surf = self.font_label.render(display_text[:60], True, (220, 220, 220))
        surface.blit(text_surf, (field_rect.x + 4, field_rect.y + 4))

        # Rendered preview
        preview_y = py + 25
        render_x = self.PREVIEW_X
        text_to_render = self.preview_text[:self.PREVIEW_MAX_CHARS]
        scale = 2

        for ch in text_to_render:
            cp = ord(ch)
            if cp in f['glyphs']:
                glyph = f['glyphs'][cp]
                gh, gw = glyph.shape
                # Render glyph
                glyph_surf = pygame.Surface((gw, gh))
                glyph_surf.fill((0, 0, 0))
                for gy in range(gh):
                    for gx in range(gw):
                        ci = int(glyph[gy, gx])
                        if ci > 0 and ci < len(palette_colors):
                            glyph_surf.set_at((gx, gy), palette_colors[ci])
                scaled = pygame.transform.scale(glyph_surf, (gw * scale, gh * scale))
                surface.blit(scaled, (render_x, preview_y))
                render_x += gw * scale + scale
            else:
                # Missing glyph - draw placeholder
                f_data = self._current_font_data()
                dw = f_data['default_width'] if f_data else 8
                render_x += dw * scale + scale

            if render_x > self.PREVIEW_X + 800:
                break

    def _render_new_font_dialog(self, surface: pygame.Surface):
        """Render new font creation dialog"""
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (0, 0, 0, 150), overlay.get_rect())
        surface.blit(overlay, (0, 0))

        dw, dh = 350, 220
        dx = (self.width - dw) // 2
        dy = (self.height - dh) // 2
        pygame.draw.rect(surface, (50, 50, 50), (dx, dy, dw, dh))
        pygame.draw.rect(surface, (200, 200, 200), (dx, dy, dw, dh), 2)

        title = self.font_title.render("Nuovo Font", True, (255, 255, 255))
        surface.blit(title, title.get_rect(center=(dx + dw // 2, dy + 22)))

        fields = [
            ("Nome:", self.new_font_name, 0),
            ("Altezza:", str(self.new_font_height), 1),
            ("Larghezza:", str(self.new_font_width), 2),
        ]
        self._dialog_field_rects = []
        for i, (label, value, field_id) in enumerate(fields):
            fy = dy + 50 + i * 38
            lbl = self.font_small.render(label, True, self.COLOR_TEXT)
            surface.blit(lbl, (dx + 20, fy + 4))
            frect = pygame.Rect(dx + 120, fy, 200, 26)
            self._dialog_field_rects.append((frect, field_id))
            fc = (60, 60, 80) if self.dialog_field_active == field_id else (40, 40, 50)
            pygame.draw.rect(surface, fc, frect)
            bc = (100, 150, 255) if self.dialog_field_active == field_id else (80, 80, 80)
            pygame.draw.rect(surface, bc, frect, 1)

            display = value
            if self.dialog_field_active == field_id:
                display = value[:self.dialog_cursor] + "|" + value[self.dialog_cursor:]
            vt = self.font_label.render(display, True, (220, 220, 220))
            surface.blit(vt, (frect.x + 5, frect.y + 7))

        # OK / Cancel buttons
        btn_w, btn_h = 80, 30
        btn_y = dy + dh - 45
        self._dialog_ok_rect = pygame.Rect(dx + dw // 2 - btn_w - 10, btn_y, btn_w, btn_h)
        self._dialog_cancel_rect = pygame.Rect(dx + dw // 2 + 10, btn_y, btn_w, btn_h)

        pygame.draw.rect(surface, (60, 120, 60), self._dialog_ok_rect)
        pygame.draw.rect(surface, (150, 200, 150), self._dialog_ok_rect, 2)
        t = self.font_small.render("Crea", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._dialog_ok_rect.center))

        pygame.draw.rect(surface, (80, 80, 80), self._dialog_cancel_rect)
        pygame.draw.rect(surface, (150, 150, 150), self._dialog_cancel_rect, 2)
        t = self.font_small.render("Annulla", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._dialog_cancel_rect.center))

    def _render_add_glyph_dialog(self, surface: pygame.Surface):
        """Render add glyph dialog"""
        overlay = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (0, 0, 0, 150), overlay.get_rect())
        surface.blit(overlay, (0, 0))

        dw, dh = 300, 140
        dx = (self.width - dw) // 2
        dy = (self.height - dh) // 2
        pygame.draw.rect(surface, (50, 50, 50), (dx, dy, dw, dh))
        pygame.draw.rect(surface, (200, 200, 200), (dx, dy, dw, dh), 2)

        title = self.font_title.render("Aggiungi carattere", True, (255, 255, 255))
        surface.blit(title, title.get_rect(center=(dx + dw // 2, dy + 22)))

        lbl = self.font_small.render("Carattere:", True, self.COLOR_TEXT)
        surface.blit(lbl, (dx + 20, dy + 54))
        frect = pygame.Rect(dx + 100, dy + 50, 170, 26)
        self._add_glyph_field_rect = frect
        pygame.draw.rect(surface, (60, 60, 80), frect)
        pygame.draw.rect(surface, (100, 150, 255), frect, 1)
        display = self.add_glyph_text[:self.add_glyph_cursor] + "|" + self.add_glyph_text[self.add_glyph_cursor:]
        vt = self.font_label.render(display, True, (220, 220, 220))
        surface.blit(vt, (frect.x + 5, frect.y + 7))

        btn_w, btn_h = 80, 28
        btn_y = dy + dh - 40
        self._add_glyph_ok_rect = pygame.Rect(dx + dw // 2 - btn_w - 10, btn_y, btn_w, btn_h)
        self._add_glyph_cancel_rect = pygame.Rect(dx + dw // 2 + 10, btn_y, btn_w, btn_h)

        pygame.draw.rect(surface, (60, 120, 60), self._add_glyph_ok_rect)
        pygame.draw.rect(surface, (150, 200, 150), self._add_glyph_ok_rect, 2)
        t = self.font_small.render("Aggiungi", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._add_glyph_ok_rect.center))

        pygame.draw.rect(surface, (80, 80, 80), self._add_glyph_cancel_rect)
        pygame.draw.rect(surface, (150, 150, 150), self._add_glyph_cancel_rect, 2)
        t = self.font_small.render("Annulla", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._add_glyph_cancel_rect.center))

    # ── Click handling ──────────────────────────────────────────

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        # Dialogs take priority
        if self.show_new_font_dialog:
            self._handle_new_font_dialog_click(mouse_x, mouse_y)
            return
        if self.show_add_glyph_dialog:
            self._handle_add_glyph_dialog_click(mouse_x, mouse_y)
            return

        # Rename mode: clicking outside finishes rename
        if self.renaming_font >= 0:
            self._finish_rename()

        # Stop preview editing if clicking outside preview field
        if self.preview_editing and hasattr(self, '_preview_field_rect'):
            if not self._preview_field_rect.collidepoint(mouse_x, mouse_y):
                self.preview_editing = False

        self._handle_font_list_click(mouse_x, mouse_y)
        self._handle_canvas_click(mouse_x, mouse_y)
        self._handle_tool_click(mouse_x, mouse_y)
        self._handle_mini_palette_click(mouse_x, mouse_y)
        self._handle_char_grid_click(mouse_x, mouse_y)
        self._handle_toolbar_buttons_click(mouse_x, mouse_y)
        self._handle_preview_click(mouse_x, mouse_y)

    def _handle_font_list_click(self, mx, my):
        if hasattr(self, 'btn_font_add') and self.btn_font_add.collidepoint(mx, my):
            self.show_new_font_dialog = True
            self.new_font_name = "font"
            self.new_font_height = 8
            self.new_font_width = 8
            self.dialog_field_active = 0
            self.dialog_cursor = len(self.new_font_name)
            return
        if hasattr(self, 'btn_font_del') and self.btn_font_del.collidepoint(mx, my):
            self.delete_font()
            return
        if hasattr(self, 'btn_font_dup') and self.btn_font_dup.collidepoint(mx, my):
            self.duplicate_font()
            return

        if not hasattr(self, '_font_list_rects'):
            return
        for rect, idx in self._font_list_rects:
            if rect.collidepoint(mx, my):
                if idx == self.current_font:
                    self.renaming_font = idx
                    self.rename_text = self.fonts[idx]['name']
                    self.rename_cursor = len(self.rename_text)
                else:
                    self.select_font(idx)
                return

    def _handle_canvas_click(self, mx, my):
        f = self._current_font_data()
        if not f:
            return

        pixel_x, pixel_y = self.canvas.screen_to_pixel(mx, my, self.CANVAS_X, self.CANVAS_Y)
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

        self._sync_glyph_from_canvas()
        self.dirty = True

    def _handle_tool_click(self, mx, my):
        if not hasattr(self, '_tool_rects'):
            return
        for i, rect in enumerate(self._tool_rects):
            if rect.collidepoint(mx, my):
                self.current_tool = i
                return

    def _handle_mini_palette_click(self, mx, my):
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
            if rect.collidepoint(mx, my):
                self.current_color = i
                return

    def _handle_char_grid_click(self, mx, my):
        # Add glyph button
        if hasattr(self, 'btn_add_glyph') and self.btn_add_glyph.collidepoint(mx, my):
            self.show_add_glyph_dialog = True
            self.add_glyph_text = ""
            self.add_glyph_cursor = 0
            return

        if not hasattr(self, '_char_grid_rects'):
            return
        for rect, cp in self._char_grid_rects:
            if rect.collidepoint(mx, my):
                self.select_glyph(cp)
                return

    def _handle_toolbar_buttons_click(self, mx, my):
        # Width controls
        if hasattr(self, 'btn_w_minus') and self.btn_w_minus.collidepoint(mx, my):
            glyph = self._current_glyph()
            if glyph is not None:
                self.set_glyph_width(glyph.shape[1] - 1)
            return
        if hasattr(self, 'btn_w_plus') and self.btn_w_plus.collidepoint(mx, my):
            glyph = self._current_glyph()
            if glyph is not None:
                self.set_glyph_width(glyph.shape[1] + 1)
            return

        # Shift buttons
        if hasattr(self, 'btn_shift_up') and self.btn_shift_up.collidepoint(mx, my):
            self.shift_glyph(0, -1)
            return
        if hasattr(self, 'btn_shift_down') and self.btn_shift_down.collidepoint(mx, my):
            self.shift_glyph(0, 1)
            return
        if hasattr(self, 'btn_shift_left') and self.btn_shift_left.collidepoint(mx, my):
            self.shift_glyph(-1, 0)
            return
        if hasattr(self, 'btn_shift_right') and self.btn_shift_right.collidepoint(mx, my):
            self.shift_glyph(1, 0)
            return

        # Remove glyph
        if hasattr(self, 'btn_remove_glyph') and self.btn_remove_glyph.collidepoint(mx, my):
            self.remove_glyph(self.current_codepoint)
            return

    def _handle_preview_click(self, mx, my):
        if hasattr(self, '_preview_field_rect') and self._preview_field_rect.collidepoint(mx, my):
            self.preview_editing = True
            self.preview_cursor = len(self.preview_text)

    def _handle_new_font_dialog_click(self, mx, my):
        # Field clicks
        if hasattr(self, '_dialog_field_rects'):
            for frect, field_id in self._dialog_field_rects:
                if frect.collidepoint(mx, my):
                    self.dialog_field_active = field_id
                    if field_id == 0:
                        self.dialog_cursor = len(self.new_font_name)
                    elif field_id == 1:
                        self.dialog_cursor = len(str(self.new_font_height))
                    else:
                        self.dialog_cursor = len(str(self.new_font_width))
                    return

        # OK
        if hasattr(self, '_dialog_ok_rect') and self._dialog_ok_rect.collidepoint(mx, my):
            name = self.new_font_name.strip() or "font"
            h = max(4, min(32, self.new_font_height))
            w = max(4, min(32, self.new_font_width))
            self.add_font(name, h, w)
            self.show_new_font_dialog = False
            return

        # Cancel
        if hasattr(self, '_dialog_cancel_rect') and self._dialog_cancel_rect.collidepoint(mx, my):
            self.show_new_font_dialog = False
            return

    def _handle_add_glyph_dialog_click(self, mx, my):
        if hasattr(self, '_add_glyph_ok_rect') and self._add_glyph_ok_rect.collidepoint(mx, my):
            for ch in self.add_glyph_text:
                self.add_glyph(ch)
            self.show_add_glyph_dialog = False
            return
        if hasattr(self, '_add_glyph_cancel_rect') and self._add_glyph_cancel_rect.collidepoint(mx, my):
            self.show_add_glyph_dialog = False
            return

    # ── Drag handling ──────────────────────────────────────────

    def handle_drag(self, mx, my):
        if self.show_new_font_dialog or self.show_add_glyph_dialog:
            return
        if self.current_tool in [self.TOOL_PENCIL, self.TOOL_ERASER]:
            pixel_x, pixel_y = self.canvas.screen_to_pixel(mx, my, self.CANVAS_X, self.CANVAS_Y)
            if 0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height:
                color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0
                self.canvas.set_pixel(pixel_x, pixel_y, color)
                self._sync_glyph_from_canvas()
                self.dirty = True

    def handle_drag_end(self):
        pass

    # ── Scroll handling ────────────────────────────────────────

    def handle_scroll(self, direction: int):
        """Handle mouse wheel for char grid scroll"""
        f = self._current_font_data()
        if not f:
            return
        total = len(f['glyphs'])
        rows_total = (total + self.CHAR_GRID_COLS - 1) // self.CHAR_GRID_COLS
        visible_rows = 5
        max_scroll = max(0, rows_total - visible_rows)
        if direction > 0:
            self.char_grid_scroll = max(0, self.char_grid_scroll - 1)
        else:
            self.char_grid_scroll = min(max_scroll, self.char_grid_scroll + 1)

    # ── Keyboard ────────────────────────────────────────────────

    def handle_key(self, event) -> bool:
        """Handle keyboard event. Returns True if consumed."""
        # Dialogs
        if self.show_new_font_dialog:
            self._handle_new_font_dialog_key(event)
            return True
        if self.show_add_glyph_dialog:
            self._handle_add_glyph_dialog_key(event)
            return True

        # Preview editing
        if self.preview_editing:
            self._handle_preview_key(event)
            return True

        # Rename mode
        if self.renaming_font >= 0:
            self._handle_rename_key(event)
            return True

        return False

    def _handle_rename_key(self, event):
        if event.key == pygame.K_RETURN:
            self._finish_rename()
        elif event.key == pygame.K_ESCAPE:
            self.renaming_font = -1
        elif event.key == pygame.K_BACKSPACE:
            if self.rename_cursor > 0:
                self.rename_text = self.rename_text[:self.rename_cursor - 1] + self.rename_text[self.rename_cursor:]
                self.rename_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.rename_cursor = max(0, self.rename_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.rename_cursor = min(len(self.rename_text), self.rename_cursor + 1)
        elif event.unicode and event.unicode.isprintable() and event.unicode not in ' /\\':
            self.rename_text = self.rename_text[:self.rename_cursor] + event.unicode + self.rename_text[self.rename_cursor:]
            self.rename_cursor += 1

    def _finish_rename(self):
        if self.renaming_font >= 0 and self.rename_text.strip():
            self.fonts[self.renaming_font]['name'] = self.rename_text.strip()
            self.dirty = True
        self.renaming_font = -1

    def _handle_preview_key(self, event):
        if event.key == pygame.K_RETURN or event.key == pygame.K_ESCAPE:
            self.preview_editing = False
        elif event.key == pygame.K_BACKSPACE:
            if self.preview_cursor > 0:
                self.preview_text = self.preview_text[:self.preview_cursor - 1] + self.preview_text[self.preview_cursor:]
                self.preview_cursor -= 1
        elif event.key == pygame.K_DELETE:
            if self.preview_cursor < len(self.preview_text):
                self.preview_text = self.preview_text[:self.preview_cursor] + self.preview_text[self.preview_cursor + 1:]
        elif event.key == pygame.K_LEFT:
            self.preview_cursor = max(0, self.preview_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.preview_cursor = min(len(self.preview_text), self.preview_cursor + 1)
        elif event.key == pygame.K_HOME:
            self.preview_cursor = 0
        elif event.key == pygame.K_END:
            self.preview_cursor = len(self.preview_text)
        elif event.unicode and event.unicode.isprintable():
            if len(self.preview_text) < self.PREVIEW_MAX_CHARS:
                self.preview_text = self.preview_text[:self.preview_cursor] + event.unicode + self.preview_text[self.preview_cursor:]
                self.preview_cursor += 1

    def _handle_new_font_dialog_key(self, event):
        if event.key == pygame.K_ESCAPE:
            self.show_new_font_dialog = False
            return
        if event.key == pygame.K_RETURN:
            name = self.new_font_name.strip() or "font"
            h = max(4, min(32, self.new_font_height))
            w = max(4, min(32, self.new_font_width))
            self.add_font(name, h, w)
            self.show_new_font_dialog = False
            return
        if event.key == pygame.K_TAB:
            self.dialog_field_active = (self.dialog_field_active + 1) % 3
            if self.dialog_field_active == 0:
                self.dialog_cursor = len(self.new_font_name)
            elif self.dialog_field_active == 1:
                self.dialog_cursor = len(str(self.new_font_height))
            else:
                self.dialog_cursor = len(str(self.new_font_width))
            return

        # Edit current field
        if self.dialog_field_active == 0:
            self._edit_text_field_name(event)
        elif self.dialog_field_active == 1:
            self._edit_text_field_height(event)
        else:
            self._edit_text_field_width(event)

    def _edit_text_field_name(self, event):
        if event.key == pygame.K_BACKSPACE:
            if self.dialog_cursor > 0:
                self.new_font_name = self.new_font_name[:self.dialog_cursor - 1] + self.new_font_name[self.dialog_cursor:]
                self.dialog_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.dialog_cursor = max(0, self.dialog_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.dialog_cursor = min(len(self.new_font_name), self.dialog_cursor + 1)
        elif event.unicode and event.unicode.isprintable() and event.unicode not in ' /\\':
            self.new_font_name = self.new_font_name[:self.dialog_cursor] + event.unicode + self.new_font_name[self.dialog_cursor:]
            self.dialog_cursor += 1

    def _edit_text_field_height(self, event):
        text = str(self.new_font_height)
        if event.key == pygame.K_BACKSPACE:
            if self.dialog_cursor > 0:
                text = text[:self.dialog_cursor - 1] + text[self.dialog_cursor:]
                self.dialog_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.dialog_cursor = max(0, self.dialog_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.dialog_cursor = min(len(text), self.dialog_cursor + 1)
        elif event.unicode and event.unicode.isdigit():
            text = text[:self.dialog_cursor] + event.unicode + text[self.dialog_cursor:]
            self.dialog_cursor += 1
        try:
            self.new_font_height = int(text) if text else 8
        except ValueError:
            pass

    def _edit_text_field_width(self, event):
        text = str(self.new_font_width)
        if event.key == pygame.K_BACKSPACE:
            if self.dialog_cursor > 0:
                text = text[:self.dialog_cursor - 1] + text[self.dialog_cursor:]
                self.dialog_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.dialog_cursor = max(0, self.dialog_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.dialog_cursor = min(len(text), self.dialog_cursor + 1)
        elif event.unicode and event.unicode.isdigit():
            text = text[:self.dialog_cursor] + event.unicode + text[self.dialog_cursor:]
            self.dialog_cursor += 1
        try:
            self.new_font_width = int(text) if text else 8
        except ValueError:
            pass

    def _handle_add_glyph_dialog_key(self, event):
        if event.key == pygame.K_ESCAPE:
            self.show_add_glyph_dialog = False
            return
        if event.key == pygame.K_RETURN:
            for ch in self.add_glyph_text:
                self.add_glyph(ch)
            self.show_add_glyph_dialog = False
            return
        if event.key == pygame.K_BACKSPACE:
            if self.add_glyph_cursor > 0:
                self.add_glyph_text = self.add_glyph_text[:self.add_glyph_cursor - 1] + self.add_glyph_text[self.add_glyph_cursor:]
                self.add_glyph_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.add_glyph_cursor = max(0, self.add_glyph_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.add_glyph_cursor = min(len(self.add_glyph_text), self.add_glyph_cursor + 1)
        elif event.unicode and event.unicode.isprintable():
            self.add_glyph_text = self.add_glyph_text[:self.add_glyph_cursor] + event.unicode + self.add_glyph_text[self.add_glyph_cursor:]
            self.add_glyph_cursor += 1

    def increment_color(self, delta: int):
        self.current_color = (self.current_color + delta) % 256
