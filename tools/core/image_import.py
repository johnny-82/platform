"""Image import utilities: in-app file browser and quantization to VGA palette"""

import numpy as np
import pygame
from pathlib import Path


class _FilePicker:
    """Modal pygame file browser for selecting image files"""

    EXTENSIONS = {'.png', '.bmp', '.gif', '.jpg', '.jpeg', '.tga', '.pcx'}

    def __init__(self, screen, title, start_dir=None, extensions=None):
        self.screen = screen
        self.title = title
        if extensions is not None:
            self.EXTENSIONS = extensions
        sw, sh = screen.get_size()
        self.dw, self.dh = min(620, sw - 40), min(500, sh - 40)
        self.dx = (sw - self.dw) // 2
        self.dy = (sh - self.dh) // 2
        self.current_dir = Path(start_dir or Path.home())
        self.entries = []
        self.scroll = 0
        self.selected = -1
        self.row_h = 24
        self.font = pygame.font.Font(None, 22)
        self.font_title = pygame.font.Font(None, 26)
        self.font_small = pygame.font.Font(None, 18)
        self._refresh()

    def _refresh(self):
        self.entries = []
        self.scroll = 0
        self.selected = -1
        try:
            items = sorted(self.current_dir.iterdir(),
                           key=lambda p: (not p.is_dir(), p.name.lower()))
            for item in items:
                if item.name.startswith('.'):
                    continue
                if item.is_dir():
                    self.entries.append((item.name + "/", True, item))
                elif item.suffix.lower() in self.EXTENSIONS:
                    self.entries.append((item.name, False, item))
        except PermissionError:
            pass

    def run(self):
        clock = pygame.time.Clock()
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return ""
                r = self._handle_event(event)
                if r is not None:
                    return r
            self._render()
            clock.tick(30)

    def _handle_event(self, event):
        """Returns filepath string when done, None to continue"""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return ""
            elif event.key == pygame.K_RETURN:
                return self._activate_selected()
            elif event.key == pygame.K_BACKSPACE:
                self._go_up()
            elif event.key == pygame.K_UP:
                if self.selected > 0:
                    self.selected -= 1
                    self._ensure_visible()
            elif event.key == pygame.K_DOWN:
                if self.selected < len(self.entries) - 1:
                    self.selected += 1
                    self._ensure_visible()
        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 1:
                return self._handle_click(event.pos)
            elif event.button == 4:
                self.scroll = max(0, self.scroll - 3)
            elif event.button == 5:
                max_scroll = max(0, len(self.entries) - self._visible_rows())
                self.scroll = min(max_scroll, self.scroll + 3)
        return None

    def _visible_rows(self):
        list_h = self.dh - 140
        return list_h // self.row_h

    def _ensure_visible(self):
        vis = self._visible_rows()
        if self.selected < self.scroll:
            self.scroll = self.selected
        elif self.selected >= self.scroll + vis:
            self.scroll = self.selected - vis + 1

    def _go_up(self):
        parent = self.current_dir.parent
        if parent != self.current_dir:
            self.current_dir = parent
            self._refresh()

    def _activate_selected(self):
        if not (0 <= self.selected < len(self.entries)):
            return None
        name, is_dir, path = self.entries[self.selected]
        if is_dir:
            self.current_dir = path
            self._refresh()
            return None
        return str(path)

    def _handle_click(self, pos):
        mx, my = pos
        # ".." button
        up_rect = pygame.Rect(self.dx + 10, self.dy + 50, 50, 26)
        if up_rect.collidepoint(mx, my):
            self._go_up()
            return None

        # Cancel button
        cancel_rect = pygame.Rect(self.dx + self.dw - 100, self.dy + self.dh - 42, 85, 30)
        if cancel_rect.collidepoint(mx, my):
            return ""

        # OK button
        ok_rect = pygame.Rect(self.dx + self.dw - 200, self.dy + self.dh - 42, 85, 30)
        if ok_rect.collidepoint(mx, my):
            r = self._activate_selected()
            return r

        # List entries
        list_y = self.dy + 82
        vis = self._visible_rows()
        for i in range(vis):
            idx = self.scroll + i
            if idx >= len(self.entries):
                break
            ey = list_y + i * self.row_h
            entry_rect = pygame.Rect(self.dx + 10, ey, self.dw - 20, self.row_h - 2)
            if entry_rect.collidepoint(mx, my):
                if idx == self.selected:
                    # Double-click: activate
                    return self._activate_selected()
                self.selected = idx
                return None
        return None

    def _render(self):
        # Dark overlay
        overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))

        # Dialog background
        dr = pygame.Rect(self.dx, self.dy, self.dw, self.dh)
        pygame.draw.rect(self.screen, (45, 45, 50), dr)
        pygame.draw.rect(self.screen, (180, 180, 180), dr, 2)

        # Title
        t = self.font_title.render(self.title, True, (220, 220, 220))
        self.screen.blit(t, (self.dx + 12, self.dy + 10))

        # Current path
        path_str = str(self.current_dir)
        if len(path_str) > 70:
            path_str = "..." + path_str[-67:]
        pt = self.font_small.render(path_str, True, (140, 170, 210))
        self.screen.blit(pt, (self.dx + 12, self.dy + 34))

        # ".." button
        up_rect = pygame.Rect(self.dx + 10, self.dy + 50, 50, 26)
        pygame.draw.rect(self.screen, (70, 70, 80), up_rect)
        pygame.draw.rect(self.screen, (120, 120, 120), up_rect, 1)
        ut = self.font_small.render(".. (su)", True, (200, 200, 230))
        self.screen.blit(ut, ut.get_rect(center=up_rect.center))

        # File count
        n_dirs = sum(1 for _, d, _ in self.entries if d)
        n_files = len(self.entries) - n_dirs
        ct = self.font_small.render(f"{n_dirs} cartelle, {n_files} immagini", True, (120, 120, 120))
        self.screen.blit(ct, (self.dx + 70, self.dy + 55))

        # List area
        list_x = self.dx + 10
        list_y = self.dy + 82
        list_w = self.dw - 20
        list_h = self.dh - 140
        pygame.draw.rect(self.screen, (30, 30, 35), (list_x, list_y, list_w, list_h))
        pygame.draw.rect(self.screen, (80, 80, 80), (list_x, list_y, list_w, list_h), 1)

        # Entries
        vis = self._visible_rows()
        for i in range(vis):
            idx = self.scroll + i
            if idx >= len(self.entries):
                break
            name, is_dir, path = self.entries[idx]
            ey = list_y + i * self.row_h
            entry_rect = pygame.Rect(list_x, ey, list_w, self.row_h - 2)

            # Background
            if idx == self.selected:
                bg = (60, 80, 120)
            else:
                bg = (40, 40, 45) if i % 2 == 0 else (36, 36, 40)
            pygame.draw.rect(self.screen, bg, entry_rect)

            # Selection highlight
            if idx == self.selected:
                pygame.draw.rect(self.screen, (100, 140, 200), entry_rect, 1)

            # Icon + name
            if is_dir:
                color = (180, 200, 230)
                icon = "[D] "
            else:
                color = (200, 200, 200)
                icon = "    "
            nt = self.font_small.render(icon + name, True, color)
            self.screen.blit(nt, (list_x + 6, ey + 4))

        # Scroll indicator
        if len(self.entries) > vis:
            si = self.font_small.render(
                f"{self.scroll + 1}-{min(self.scroll + vis, len(self.entries))}/{len(self.entries)}",
                True, (90, 90, 90))
            self.screen.blit(si, (list_x + list_w - 80, list_y + list_h + 3))

        # Buttons
        cancel_rect = pygame.Rect(self.dx + self.dw - 100, self.dy + self.dh - 42, 85, 30)
        pygame.draw.rect(self.screen, (80, 60, 60), cancel_rect)
        pygame.draw.rect(self.screen, (140, 140, 140), cancel_rect, 1)
        ct = self.font.render("Annulla", True, (220, 220, 220))
        self.screen.blit(ct, ct.get_rect(center=cancel_rect.center))

        ok_rect = pygame.Rect(self.dx + self.dw - 200, self.dy + self.dh - 42, 85, 30)
        has_file = (0 <= self.selected < len(self.entries)
                    and not self.entries[self.selected][1])
        ok_bg = (60, 120, 60) if has_file else (50, 50, 50)
        ok_tc = (255, 255, 255) if has_file else (100, 100, 100)
        pygame.draw.rect(self.screen, ok_bg, ok_rect)
        pygame.draw.rect(self.screen, (140, 140, 140), ok_rect, 1)
        ot = self.font.render("Apri", True, ok_tc)
        self.screen.blit(ot, ot.get_rect(center=ok_rect.center))

        # Selected file name at bottom
        if has_file:
            sel_name = self.entries[self.selected][0]
            st = self.font_small.render(sel_name, True, (150, 200, 150))
            self.screen.blit(st, (self.dx + 12, self.dy + self.dh - 38))

        pygame.display.flip()


def open_file_dialog(title="Importa immagine", start_dir=None, extensions=None):
    """Open an in-app file browser to select a file.

    Args:
        title: Dialog title
        start_dir: Starting directory (default: user home)
        extensions: Set of extensions to filter (default: image extensions)

    Returns:
        File path string, or empty string if cancelled.
    """
    screen = pygame.display.get_surface()
    if screen is None:
        return ""
    picker = _FilePicker(screen, title, start_dir, extensions=extensions)
    return picker.run()


def import_image(filepath, palette, target_w=None, target_h=None,
                 use_alpha=False, transparent_idx=0xFF):
    """Load an image and quantize it to VGA palette indices.

    Args:
        filepath: Path to image file (PNG, BMP, etc.)
        palette: VGAPalette instance
        target_w: Resize to this width (None = keep original)
        target_h: Resize to this height (None = keep original)
        use_alpha: If True, pixels with alpha < 128 become transparent_idx
        transparent_idx: Palette index for transparent pixels

    Returns:
        numpy array (h, w) of uint8 palette indices, or None on error.
    """
    try:
        surface = pygame.image.load(filepath)
        if use_alpha:
            surface = surface.convert_alpha()
        else:
            surface = surface.convert()

        # Resize if target dimensions specified
        if target_w and target_h:
            surface = pygame.transform.scale(surface, (target_w, target_h))

        w, h = surface.get_size()

        # Extract RGB array: pygame returns (w, h, 3), transpose to (h, w, 3)
        rgb = pygame.surfarray.array3d(surface)
        rgb = np.transpose(rgb, (1, 0, 2)).astype(np.float32)

        # Extract alpha channel if needed
        alpha = None
        if use_alpha:
            try:
                alpha = pygame.surfarray.array_alpha(surface)
                alpha = np.transpose(alpha)  # -> (h, w)
            except Exception:
                alpha = None

        # Build 8-bit palette lookup table: (256, 3)
        pal = np.zeros((palette.PALETTE_SIZE, 3), dtype=np.float32)
        for i in range(palette.PALETTE_SIZE):
            r, g, b = palette.colors[i]
            pal[i, 0] = (r * 255.0 / 63) if r > 0 else 0
            pal[i, 1] = (g * 255.0 / 63) if g > 0 else 0
            pal[i, 2] = (b * 255.0 / 63) if b > 0 else 0

        # Quantize: nearest-color by Euclidean distance, processed in chunks
        pixels = rgb.reshape(-1, 3)
        n = pixels.shape[0]
        result = np.zeros(n, dtype=np.uint8)

        chunk_size = 1024
        for start in range(0, n, chunk_size):
            end = min(start + chunk_size, n)
            diff = pixels[start:end, np.newaxis, :] - pal[np.newaxis, :, :]
            dist = np.sum(diff * diff, axis=2)
            result[start:end] = np.argmin(dist, axis=1).astype(np.uint8)

        result = result.reshape(h, w)

        # Apply transparency mask
        if alpha is not None:
            result[alpha < 128] = transparent_idx

        return result

    except Exception as e:
        print(f"Errore importazione immagine: {e}")
        return None
