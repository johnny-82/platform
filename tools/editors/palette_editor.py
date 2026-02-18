"""Palette editor for 256-color VGA palettes"""

import pygame
import sys
import os
from typing import Optional, Tuple
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import VGAPalette
from core.image_import import open_file_dialog


class PaletteEditor:
    """256-color VGA palette editor with color picker"""

    # Layout constants
    GRID_COLS = 16
    GRID_ROWS = 16
    SWATCH_SIZE = 36
    GRID_PADDING = 15
    SPACING = 2

    # RGB Slider constants
    SLIDER_WIDTH = 300
    SLIDER_HEIGHT = 28
    SLIDER_Y_SPACING = 40

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_GRID_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TRANSPARENT = (255, 0, 255)
    COLOR_TEXT = (200, 200, 200)

    # Gradient states
    GRAD_IDLE = 0
    GRAD_SELECT_START = 1
    GRAD_SELECT_END = 2
    GRAD_READY = 3

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        self.palette = palette
        self.width = width
        self.height = height
        self.selected_index = 0
        self.dragging_slider = -1  # -1=none, 0=R, 1=G, 2=B

        # Layout (below tab bar which ends at y=120)
        self.grid_x = self.GRID_PADDING
        self.grid_y = 160

        # Color picker sliders (RGB)
        self.slider_x = self.grid_x + (self.SWATCH_SIZE + self.SPACING) * self.GRID_COLS + 30
        self.slider_y = self.grid_y + 20

        # Preview
        self.preview_x = self.slider_x
        self.preview_y = self.slider_y + 200
        self.preview_size = 120

        # Gradient tool
        self.gradient_state = self.GRAD_IDLE
        self.gradient_start = -1
        self.gradient_end = -1

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # Export/Import button rects (initialized in render)
        self.btn_export_gpl = None
        self.btn_import_gpl = None

        # Dirty flag (unsaved changes)
        self.dirty = False

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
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

            # Highlight selected color (outside, blinking)
            if i == self.selected_index:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 1)

            # Gradient start/end markers
            if i == self.gradient_start and self.gradient_state != self.GRAD_IDLE:
                pygame.draw.rect(surface, (0, 255, 0), rect.inflate(4, 4), 1)
            if i == self.gradient_end and self.gradient_state >= self.GRAD_READY:
                pygame.draw.rect(surface, (255, 100, 0), rect.inflate(4, 4), 1)

            # Gradient range highlight
            if (self.gradient_state >= self.GRAD_READY and
                self.gradient_start >= 0 and self.gradient_end >= 0):
                lo = min(self.gradient_start, self.gradient_end)
                hi = max(self.gradient_start, self.gradient_end)
                if lo <= i <= hi:
                    mark_surf = pygame.Surface((self.SWATCH_SIZE, self.SWATCH_SIZE), pygame.SRCALPHA)
                    pygame.draw.rect(mark_surf, (255, 255, 255, 40), mark_surf.get_rect())
                    surface.blit(mark_surf, (x, y))

            # Mark transparency index
            if i == self.palette.transparency_index:
                pygame.draw.line(surface, self.COLOR_TRANSPARENT, rect.topleft, rect.bottomright, 2)
                pygame.draw.line(surface, self.COLOR_TRANSPARENT, rect.topright, rect.bottomleft, 2)

        # Draw color picker section
        self._render_color_picker(surface, palette_colors)

        # Draw preview
        self._render_preview(surface, palette_colors)

        # Draw gradient tool
        self._render_gradient_tool(surface, palette_colors)

        # Draw export GPL button
        self._render_export_button(surface)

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

    def _render_gradient_tool(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render gradient/shade tool UI"""
        gx = self.slider_x
        gy = self.preview_y + self.preview_size + 30

        # Title
        title = self.font_small.render("Sfumatura", True, self.COLOR_TEXT)
        surface.blit(title, (gx, gy - 20))

        # Status message
        state_msgs = {
            self.GRAD_IDLE: "Clicca 'Da' per iniziare",
            self.GRAD_SELECT_START: "Seleziona il colore di partenza...",
            self.GRAD_SELECT_END: "Seleziona il colore di arrivo...",
            self.GRAD_READY: "Pronto! Clicca 'Sfuma' per applicare",
        }
        msg_color = (150, 200, 150) if self.gradient_state == self.GRAD_READY else (150, 150, 150)
        msg = self.font_label.render(state_msgs[self.gradient_state], True, msg_color)
        surface.blit(msg, (gx, gy))

        # "Da" (from) button + color preview
        btn_w, btn_h = 50, 24
        self.btn_grad_start = pygame.Rect(gx, gy + 20, btn_w, btn_h)
        active = self.gradient_state == self.GRAD_SELECT_START
        bg = (80, 150, 80) if active else (60, 90, 60)
        pygame.draw.rect(surface, bg, self.btn_grad_start)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_grad_start, 1)
        t = self.font_btn.render("Da", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_grad_start.center))

        # Show start color
        if self.gradient_start >= 0 and self.gradient_start < len(palette_colors):
            sc = palette_colors[self.gradient_start]
            cr = pygame.Rect(gx + btn_w + 8, gy + 20, btn_h, btn_h)
            pygame.draw.rect(surface, sc, cr)
            pygame.draw.rect(surface, (150, 150, 150), cr, 1)
            idx_text = self.font_label.render(f"#{self.gradient_start}", True, self.COLOR_TEXT)
            surface.blit(idx_text, (cr.right + 5, cr.y + 6))

        # "A" (to) button + color preview
        self.btn_grad_end = pygame.Rect(gx + 150, gy + 20, btn_w, btn_h)
        active = self.gradient_state == self.GRAD_SELECT_END
        bg = (150, 120, 50) if active else (90, 70, 40)
        pygame.draw.rect(surface, bg, self.btn_grad_end)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_grad_end, 1)
        t = self.font_btn.render("A", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_grad_end.center))

        # Show end color
        if self.gradient_end >= 0 and self.gradient_end < len(palette_colors):
            ec = palette_colors[self.gradient_end]
            cr = pygame.Rect(gx + 150 + btn_w + 8, gy + 20, btn_h, btn_h)
            pygame.draw.rect(surface, ec, cr)
            pygame.draw.rect(surface, (150, 150, 150), cr, 1)
            idx_text = self.font_label.render(f"#{self.gradient_end}", True, self.COLOR_TEXT)
            surface.blit(idx_text, (cr.right + 5, cr.y + 6))

        # "Sfuma" button
        self.btn_grad_apply = pygame.Rect(gx, gy + 55, 100, 28)
        can_apply = self.gradient_state == self.GRAD_READY
        bg = (100, 160, 100) if can_apply else (50, 50, 50)
        pygame.draw.rect(surface, bg, self.btn_grad_apply)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_grad_apply, 1)
        tc = (255, 255, 255) if can_apply else (100, 100, 100)
        t = self.font_btn.render("Sfuma", True, tc)
        surface.blit(t, t.get_rect(center=self.btn_grad_apply.center))

        # "Reset" button
        self.btn_grad_reset = pygame.Rect(gx + 110, gy + 55, 70, 28)
        pygame.draw.rect(surface, (80, 60, 60), self.btn_grad_reset)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_grad_reset, 1)
        t = self.font_btn.render("Reset", True, (200, 200, 200))
        surface.blit(t, t.get_rect(center=self.btn_grad_reset.center))

        # Preview gradient strip
        if (self.gradient_state >= self.GRAD_READY and
            self.gradient_start >= 0 and self.gradient_end >= 0):
            strip_y = gy + 92
            label = self.font_label.render("Anteprima:", True, self.COLOR_TEXT)
            surface.blit(label, (gx, strip_y - 14))

            lo = min(self.gradient_start, self.gradient_end)
            hi = max(self.gradient_start, self.gradient_end)
            count = hi - lo + 1
            if count > 1:
                r1, g1, b1 = self.palette.get_color(self.gradient_start)
                r2, g2, b2 = self.palette.get_color(self.gradient_end)
                strip_w = min(count * 12, 280)
                cell_w = max(2, strip_w // count)
                for j in range(count):
                    t_val = j / (count - 1)
                    r = int(r1 + (r2 - r1) * t_val)
                    g = int(g1 + (g2 - g1) * t_val)
                    b = int(b1 + (b2 - b1) * t_val)
                    # Scale to pygame (0-255)
                    pr = (r * 255) // 63 if r > 0 else 0
                    pg = (g * 255) // 63 if g > 0 else 0
                    pb = (b * 255) // 63 if b > 0 else 0
                    cr = pygame.Rect(gx + j * cell_w, strip_y, cell_w, 16)
                    pygame.draw.rect(surface, (pr, pg, pb), cr)

    def _render_export_button(self, surface: pygame.Surface) -> None:
        """Render GPL export and import buttons below the gradient tool"""
        gx = self.slider_x
        gy = self.preview_y + self.preview_size + 30  # same base as gradient

        # Position below gradient tool area (gradient uses ~110px)
        btn_y = gy + 120
        self.btn_export_gpl = pygame.Rect(gx, btn_y, 120, 28)
        pygame.draw.rect(surface, (60, 80, 120), self.btn_export_gpl)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_export_gpl, 1)
        t = self.font_btn.render("Esporta GPL", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_export_gpl.center))

        self.btn_import_gpl = pygame.Rect(gx + 130, btn_y, 120, 28)
        pygame.draw.rect(surface, (80, 100, 60), self.btn_import_gpl)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_import_gpl, 1)
        t = self.font_btn.render("Importa GPL", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_import_gpl.center))

    def _export_gpl(self, filepath: str) -> bool:
        """Export palette as GIMP Palette (.gpl) file"""
        try:
            name = Path(filepath).stem
            with open(filepath, 'w') as f:
                f.write("GIMP Palette\n")
                f.write(f"Name: {name}\n")
                f.write("Columns: 16\n")
                f.write("#\n")
                for i in range(self.palette.PALETTE_SIZE):
                    r, g, b = self.palette.get_color(i)
                    # Scale from VGA 6-bit (0-63) to 8-bit (0-255)
                    r8 = (r * 255 // 63) if r > 0 else 0
                    g8 = (g * 255 // 63) if g > 0 else 0
                    b8 = (b * 255 // 63) if b > 0 else 0
                    f.write(f"{r8:3d} {g8:3d} {b8:3d}\tIndex {i}\n")
            print(f"✓ GPL esportato: {filepath}")
            return True
        except Exception as e:
            print(f"Errore esportazione GPL: {e}")
            return False

    def _import_gpl(self, filepath: str) -> bool:
        """Import palette from GIMP Palette (.gpl) file"""
        try:
            with open(filepath, 'r') as f:
                lines = f.readlines()

            color_index = 0
            for line in lines:
                line = line.strip()
                # Skip header lines and comments
                if not line or line.startswith('GIMP Palette') or line.startswith('Name:') \
                   or line.startswith('Columns:') or line.startswith('#'):
                    continue

                # Parse RGB values (space-separated, possibly with tab-separated comment)
                parts = line.split()
                if len(parts) >= 3:
                    try:
                        r8 = int(parts[0])
                        g8 = int(parts[1])
                        b8 = int(parts[2])
                        # Convert 8-bit (0-255) to 6-bit VGA (0-63)
                        r6 = r8 * 63 // 255
                        g6 = g8 * 63 // 255
                        b6 = b8 * 63 // 255
                        if color_index < self.palette.PALETTE_SIZE:
                            self.palette.set_color(color_index, r6, g6, b6)
                            color_index += 1
                    except ValueError:
                        continue

            self.dirty = True
            print(f"✓ GPL importato: {filepath} ({color_index} colori)")
            return True
        except Exception as e:
            print(f"Errore importazione GPL: {e}")
            return False

    def _apply_gradient(self):
        """Apply linear gradient between start and end colors"""
        if self.gradient_start < 0 or self.gradient_end < 0:
            return

        lo = min(self.gradient_start, self.gradient_end)
        hi = max(self.gradient_start, self.gradient_end)
        count = hi - lo + 1
        if count < 2:
            return

        r1, g1, b1 = self.palette.get_color(self.gradient_start)
        r2, g2, b2 = self.palette.get_color(self.gradient_end)

        for j in range(count):
            t = j / (count - 1)
            r = int(r1 + (r2 - r1) * t + 0.5)
            g = int(g1 + (g2 - g1) * t + 0.5)
            b = int(b1 + (b2 - b1) * t + 0.5)
            idx = lo + j if self.gradient_start <= self.gradient_end else hi - j
            self.palette.set_color(idx, r, g, b)

        self.dirty = True
        self.gradient_state = self.GRAD_IDLE
        self.gradient_start = -1
        self.gradient_end = -1
        print(f"✓ Sfumatura applicata: colori {lo}-{hi}")

    def handle_click(self, mouse_x: int, mouse_y: int, assets_path: str = None) -> None:
        # Check export GPL button
        if self.btn_export_gpl is not None and self.btn_export_gpl.collidepoint(mouse_x, mouse_y):
            if assets_path:
                gpl_path = os.path.join(assets_path, "bg_pal.gpl")
                self._export_gpl(gpl_path)
            return

        # Check import GPL button
        if self.btn_import_gpl is not None and self.btn_import_gpl.collidepoint(mouse_x, mouse_y):
            filepath = open_file_dialog("Importa palette GPL", extensions={'.gpl'})
            if filepath:
                self._import_gpl(filepath)
            return

        # Check gradient buttons first
        if hasattr(self, 'btn_grad_start') and self.btn_grad_start.collidepoint(mouse_x, mouse_y):
            self.gradient_state = self.GRAD_SELECT_START
            return
        if hasattr(self, 'btn_grad_end') and self.btn_grad_end.collidepoint(mouse_x, mouse_y):
            if self.gradient_start >= 0:
                self.gradient_state = self.GRAD_SELECT_END
            return
        if hasattr(self, 'btn_grad_apply') and self.btn_grad_apply.collidepoint(mouse_x, mouse_y):
            if self.gradient_state == self.GRAD_READY:
                self._apply_gradient()
            return
        if hasattr(self, 'btn_grad_reset') and self.btn_grad_reset.collidepoint(mouse_x, mouse_y):
            self.gradient_state = self.GRAD_IDLE
            self.gradient_start = -1
            self.gradient_end = -1
            return

        # Check color grid clicks
        for i in range(self.palette.PALETTE_SIZE):
            row = i // self.GRID_COLS
            col = i % self.GRID_COLS

            x = self.grid_x + col * (self.SWATCH_SIZE + self.SPACING)
            y = self.grid_y + row * (self.SWATCH_SIZE + self.SPACING)
            rect = pygame.Rect(x, y, self.SWATCH_SIZE, self.SWATCH_SIZE)

            if rect.collidepoint(mouse_x, mouse_y):
                self.selected_index = i

                # Handle gradient selection states
                if self.gradient_state == self.GRAD_SELECT_START:
                    self.gradient_start = i
                    self.gradient_state = self.GRAD_SELECT_END
                    print(f"✓ Sfumatura: colore di partenza = {i}")
                elif self.gradient_state == self.GRAD_SELECT_END:
                    self.gradient_end = i
                    self.gradient_state = self.GRAD_READY
                    print(f"✓ Sfumatura: colore di arrivo = {i}")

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
        self.dirty = True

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
        result = self.palette.save_raw(filepath)
        if result:
            self.dirty = False
        return result

    def load_palette(self, filepath: str) -> bool:
        """Load palette from file"""
        return self.palette.load_raw(filepath)
