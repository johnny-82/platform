"""Part editor panel: draw small sprites attached to bones."""

import pygame
import numpy as np
from typing import Optional, Tuple, List

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, SkeletonPart


class PartEditor:
    """Panel for editing skeleton parts (small pixel art sprites).

    Layout: top row has part list (left) and palette (right) side by side,
    then properties, then a large canvas area below.
    """

    COLOR_BG = (30, 30, 35)
    COLOR_TEXT = (200, 200, 200)
    COLOR_ANCHOR = (255, 80, 80)
    TRANSPARENT = 0xFF

    TOOLS = ['Pencil', 'Eraser', 'Fill', 'Eyedrop', 'Light', 'Dark', 'Preserva']
    TOOL_PENCIL = 0
    TOOL_ERASER = 1
    TOOL_FILL = 2
    TOOL_EYEDROP = 3
    TOOL_LIGHT = 4
    TOOL_DARK = 5
    TOOL_PRESERVE = 6

    def __init__(self, x: int, y: int, w: int, h: int):
        self.panel_x = x
        self.panel_y = y
        self.panel_w = w
        self.panel_h = h

        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1
        self.brush_size = 1
        self.mirror_x = False   # disegno simmetrico sinistra/destra
        self.mirror_y = False   # disegno simmetrico su/giù
        self.zoom = 12
        self.canvas: Optional[DrawingCanvas] = None
        self._canvas_part = None    # parte a cui appartiene il disegno nel canvas
        self.current_part_idx = -1
        self.part_scroll = 0

        self.font_small = pygame.font.Font(None, 18)
        self.font_label = pygame.font.Font(None, 22)
        self.font_btn = pygame.font.Font(None, 24)

        self._drag_mode = 'none'
        self._preserve_paint_value = True
        self._part_list_rects = []
        self._tool_btn_rects = []
        self._action_btn_rects = []
        self._size_btn_rects = []
        self._bone_btn_rect = None
        self._anchor2_btn_rect = None
        self._zorder_minus_rect = None
        self._zorder_plus_rect = None
        self._canvas_x = 0
        self._canvas_y = 0
        self._pal_y = 0
        self._pal_sw = 10
        self._pal_cols = 16

        # Shade LUTs for light/dark tools
        self._shade_lut_light = None
        self._shade_lut_dark = None
        self._shade_palette_id = None

        # Text editing for part name
        self._editing_name = False
        self._name_text = ""
        self._name_rect = None

    def _sync_canvas(self, parts: list):
        if 0 <= self.current_part_idx < len(parts):
            part = parts[self.current_part_idx]
            ph, pw = part.pixels.shape
            # Calculate zoom to fill available canvas area
            avail_w = self.panel_w - 20
            avail_h = self.panel_h - 380  # rough estimate of space used by other UI
            max_zoom = min(avail_w // max(1, pw), avail_h // max(1, ph))
            self.zoom = max(4, min(20, max_zoom))
            self.canvas = DrawingCanvas(pw, ph, zoom=self.zoom)
            self.canvas.load_data(part.pixels)
            self._canvas_part = part
        else:
            self.canvas = None
            self._canvas_part = None

    def _sync_part_from_canvas(self, parts: list):
        if self.canvas and 0 <= self.current_part_idx < len(parts):
            # Dopo "Carica" lo stesso indice è di un'altra parte: scriverci
            # il vecchio disegno la rovinerebbe
            if parts[self.current_part_idx] is self._canvas_part:
                self._canvas_part.pixels = self.canvas.copy_data()

    def select_part(self, idx: int, parts: list):
        self._sync_part_from_canvas(parts)
        self.current_part_idx = idx
        self._editing_name = False
        self._sync_canvas(parts)

    def render(self, surface: pygame.Surface, parts: list, bones_dict: dict,
               palette_colors: list):
        # Progetto appena caricato o sostituito: il canvas va riallineato
        current = (parts[self.current_part_idx]
                   if 0 <= self.current_part_idx < len(parts) else None)
        if current is not self._canvas_part:
            self._sync_canvas(parts)
        self._ensure_shade_luts(palette_colors)
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        pygame.draw.rect(surface, self.COLOR_BG, panel)
        pygame.draw.rect(surface, (80, 80, 80), panel, 1)

        title = self.font_label.render("Parti", True, self.COLOR_TEXT)
        surface.blit(title, (self.panel_x + 5, self.panel_y + 3))

        # --- Top row: part list (left) | palette (right) ---
        top_y = self.panel_y + 24
        list_w = self.panel_w - 190  # left column width
        pal_x = self.panel_x + list_w + 5  # palette column x

        # Part list (left column)
        self._part_list_rects = []
        max_visible = 10
        for i in range(max_visible):
            idx = self.part_scroll + i
            if idx >= len(parts):
                break
            part = parts[idx]
            rect = pygame.Rect(self.panel_x + 5, top_y + i * 20, list_w - 10, 18)
            self._part_list_rects.append((rect, idx))
            bg = (60, 80, 120) if idx == self.current_part_idx else (45, 45, 50)
            pygame.draw.rect(surface, bg, rect)
            lbl = f"{part.name} [{part.bone_name}] z:{part.z_order}"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            surface.blit(t, (rect.x + 3, rect.y + 2))

        # Scroll indicator
        if len(parts) > max_visible:
            ind = self.font_small.render(
                f"{self.part_scroll + 1}-{min(self.part_scroll + max_visible, len(parts))}/{len(parts)}",
                True, (100, 100, 100))
            surface.blit(ind, (self.panel_x + list_w - ind.get_width() - 12, self.panel_y + 3))

        # Add/Remove/Dup buttons below list
        btn_y = top_y + max_visible * 20 + 3
        btn_w = 35
        self._action_btn_rects = []
        for i, (label, color) in enumerate([
            ("+", (60, 120, 60)), ("-", (120, 60, 60)), ("Dup", (60, 80, 120)),
        ]):
            rect = pygame.Rect(self.panel_x + 5 + i * (btn_w + 3), btn_y, btn_w, 18)
            self._action_btn_rects.append(rect)
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        # Palette (right column, 16x16 grid)
        sw = self._pal_sw
        cols = self._pal_cols
        self._pal_y = top_y
        for i in range(min(256, len(palette_colors))):
            row = i // cols
            col = i % cols
            px = pal_x + col * (sw + 1)
            py = top_y + row * (sw + 1)
            pygame.draw.rect(surface, palette_colors[i], (px, py, sw, sw))
            if i == self.current_color:
                pygame.draw.rect(surface, (255, 255, 255), (px - 1, py - 1, sw + 2, sw + 2), 1)

        # --- Properties section (below top row) ---
        prop_y = top_y + max(max_visible * 20 + 24, 16 * (sw + 1) + 4)

        if 0 <= self.current_part_idx < len(parts):
            part = parts[self.current_part_idx]
            ph, pw = part.pixels.shape

            # Row 1: Name (editable) | Bone | Z-order
            # Name
            name_lbl = self.font_small.render("Nome:", True, (150, 150, 150))
            surface.blit(name_lbl, (self.panel_x + 5, prop_y + 2))
            self._name_rect = pygame.Rect(self.panel_x + 48, prop_y, 100, 18)
            name_bg = (60, 60, 80) if self._editing_name else (45, 45, 50)
            pygame.draw.rect(surface, name_bg, self._name_rect)
            pygame.draw.rect(surface, (100, 100, 100), self._name_rect, 1)
            display_name = self._name_text + "_" if self._editing_name else part.name
            t = self.font_small.render(display_name, True, (220, 220, 220))
            surface.blit(t, (self._name_rect.x + 3, self._name_rect.y + 2))

            # Bone
            bone_lbl = self.font_small.render(f"Bone: {part.bone_name}", True, self.COLOR_TEXT)
            surface.blit(bone_lbl, (self.panel_x + 158, prop_y + 2))
            self._bone_btn_rect = pygame.Rect(self.panel_x + 280, prop_y, 40, 18)
            pygame.draw.rect(surface, (60, 60, 80), self._bone_btn_rect)
            pygame.draw.rect(surface, (120, 120, 120), self._bone_btn_rect, 1)
            t = self.font_small.render("Cicla", True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=self._bone_btn_rect.center))

            # Z-order
            zo_lbl = self.font_small.render(f"Z:{part.z_order}", True, self.COLOR_TEXT)
            surface.blit(zo_lbl, (self.panel_x + 328, prop_y + 2))
            self._zorder_minus_rect = pygame.Rect(self.panel_x + 358, prop_y, 18, 18)
            self._zorder_plus_rect = pygame.Rect(self.panel_x + 378, prop_y, 18, 18)
            pygame.draw.rect(surface, (60, 60, 80), self._zorder_minus_rect)
            pygame.draw.rect(surface, (60, 60, 80), self._zorder_plus_rect)
            pygame.draw.rect(surface, (120, 120, 120), self._zorder_minus_rect, 1)
            pygame.draw.rect(surface, (120, 120, 120), self._zorder_plus_rect, 1)
            t = self.font_small.render("-", True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=self._zorder_minus_rect.center))
            t = self.font_small.render("+", True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=self._zorder_plus_rect.center))

            # Row 2: Size | Anchors
            row2_y = prop_y + 20
            sz_lbl = self.font_small.render(f"Dim: {pw}x{ph}", True, self.COLOR_TEXT)
            surface.blit(sz_lbl, (self.panel_x + 5, row2_y + 2))
            self._size_btn_rects = []
            sbx = self.panel_x + 72
            for label in ["W-", "W+", "H-", "H+"]:
                rect = pygame.Rect(sbx, row2_y, 26, 18)
                self._size_btn_rects.append((rect, label))
                pygame.draw.rect(surface, (60, 60, 80), rect)
                pygame.draw.rect(surface, (120, 120, 120), rect, 1)
                t = self.font_small.render(label, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))
                sbx += 28

            # Render scale
            rs = getattr(part, 'render_scale', 1)
            rs_lbl = self.font_small.render(f"Ris:", True, (150, 150, 150))
            surface.blit(rs_lbl, (sbx + 6, row2_y + 2))
            self._scale_btn_rects = []
            rsx = sbx + 30
            for sv in [1, 2, 3]:
                label = f"{sv}x"
                rect = pygame.Rect(rsx, row2_y, 22, 18)
                self._scale_btn_rects.append((rect, sv))
                bg = (100, 130, 80) if rs == sv else (60, 60, 80)
                pygame.draw.rect(surface, bg, rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
                t = self.font_small.render(label, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))
                rsx += 24

            # Anchors
            anch_x = rsx + 6
            a1_lbl = self.font_small.render(f"A1:({part.anchor_x},{part.anchor_y})", True, self.COLOR_TEXT)
            surface.blit(a1_lbl, (anch_x, row2_y + 2))
            a2_str = f"({part.anchor2_x},{part.anchor2_y})" if part.anchor2_x is not None else "off"
            a2_color = (255, 200, 100) if part.anchor2_x is not None else (100, 100, 100)
            a2_lbl = self.font_small.render(f"A2:{a2_str}", True, a2_color)
            a2_lbl_x = anch_x + a1_lbl.get_width() + 10
            surface.blit(a2_lbl, (a2_lbl_x, row2_y + 2))
            self._anchor2_btn_rect = pygame.Rect(a2_lbl_x + a2_lbl.get_width() + 4, row2_y, 26, 18)
            a2_btn_color = (120, 80, 40) if part.anchor2_x is not None else (60, 60, 80)
            pygame.draw.rect(surface, a2_btn_color, self._anchor2_btn_rect)
            pygame.draw.rect(surface, (120, 120, 120), self._anchor2_btn_rect, 1)
            a2_sym = "X" if part.anchor2_x is not None else "+"
            t = self.font_small.render(a2_sym, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=self._anchor2_btn_rect.center))

            # Row 3: Tools (2 rows)
            row3_y = row2_y + 22
            self._tool_btn_rects = []
            tools_per_row = 4
            btn_w = 55
            for i, name in enumerate(self.TOOLS):
                row = i // tools_per_row
                col = i % tools_per_row
                rect = pygame.Rect(self.panel_x + 5 + col * btn_w, row3_y + row * 20, btn_w - 3, 18)
                self._tool_btn_rects.append((rect, i))
                bg = (100, 150, 255) if i == self.current_tool else (60, 60, 60)
                pygame.draw.rect(surface, bg, rect)
                pygame.draw.rect(surface, (120, 120, 120), rect, 1)
                t = self.font_small.render(name, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))

            # Brush size selector (next to second row of tools)
            self._brush_btn_rects = {}
            bs_x = self.panel_x + 5 + tools_per_row * btn_w + 6
            bs_lbl = self.font_small.render(f"Pen:{self.brush_size}", True, (150, 150, 150))
            surface.blit(bs_lbl, (bs_x, row3_y + 2))
            bs_x += bs_lbl.get_width() + 4
            for sz in [1, 2, 3, 5]:
                label = str(sz)
                rect = pygame.Rect(bs_x, row3_y, 20, 18)
                self._brush_btn_rects[sz] = rect
                bg = (100, 130, 80) if self.brush_size == sz else (60, 60, 80)
                pygame.draw.rect(surface, bg, rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
                t = self.font_small.render(label, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))
                bs_x += 22

            # Simmetria: ogni tratto viene ripetuto dall'altra parte
            self._mirror_btn_rects = {}
            bs_x += 8
            sym_lbl = self.font_small.render("Simm:", True, (150, 150, 150))
            surface.blit(sym_lbl, (bs_x, row3_y + 2))
            bs_x += sym_lbl.get_width() + 4
            for key, label, active in [('x', 'Sx/Dx', self.mirror_x),
                                       ('y', 'Su/Giù', self.mirror_y)]:
                rect = pygame.Rect(bs_x, row3_y, 48, 18)
                self._mirror_btn_rects[key] = rect
                pygame.draw.rect(surface, (40, 130, 150) if active else (60, 60, 80), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
                t = self.font_small.render(label, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))
                bs_x += 50

            # Shift buttons (arrow pad) - second row right side
            self._shift_btn_rects = {}
            pad_x = self.panel_x + 5 + tools_per_row * btn_w + 6
            for i, (key, sym) in enumerate([('left', '<'), ('up', '^'), ('down', 'v'), ('right', '>')]):
                rect = pygame.Rect(pad_x + i * 22, row3_y + 20, 20, 18)
                self._shift_btn_rects[key] = rect
                pygame.draw.rect(surface, (70, 70, 80), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
                t = self.font_small.render(sym, True, (200, 200, 200))
                surface.blit(t, t.get_rect(center=rect.center))

            # FlipH / FlipV buttons
            self._flip_btn_rects = {}
            flip_x = pad_x + 4 * 22 + 6
            for i, (key, label) in enumerate([('fliph', 'FlipH'), ('flipv', 'FlipV')]):
                rect = pygame.Rect(flip_x + i * 42, row3_y + 20, 40, 18)
                self._flip_btn_rects[key] = rect
                pygame.draw.rect(surface, (90, 80, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
                t = self.font_small.render(label, True, (255, 255, 200))
                surface.blit(t, t.get_rect(center=rect.center))

            # --- Canvas (remaining space) ---
            canvas_y = row3_y + 44
            self._canvas_x = self.panel_x + 10
            self._canvas_y = canvas_y
            if self.canvas:
                cs = self.canvas.render(palette_colors)
                if cs:
                    surface.blit(cs, (self._canvas_x, self._canvas_y))
                    # Grid
                    for gx in range(pw + 1):
                        lx = self._canvas_x + gx * self.zoom
                        pygame.draw.line(surface, (60, 60, 60),
                                         (lx, self._canvas_y),
                                         (lx, self._canvas_y + ph * self.zoom), 1)
                    for gy in range(ph + 1):
                        ly = self._canvas_y + gy * self.zoom
                        pygame.draw.line(surface, (60, 60, 60),
                                         (self._canvas_x, ly),
                                         (self._canvas_x + pw * self.zoom, ly), 1)
                    # Assi di simmetria
                    if self.mirror_x:
                        lx = self._canvas_x + pw * self.zoom // 2
                        pygame.draw.line(surface, (0, 220, 255), (lx, self._canvas_y),
                                         (lx, self._canvas_y + ph * self.zoom), 2)
                    if self.mirror_y:
                        ly = self._canvas_y + ph * self.zoom // 2
                        pygame.draw.line(surface, (0, 220, 255), (self._canvas_x, ly),
                                         (self._canvas_x + pw * self.zoom, ly), 2)
                    # Preserve mask overlay (green dot on preserved pixels)
                    if hasattr(part, 'preserve_mask'):
                        for py in range(ph):
                            for px in range(pw):
                                if part.preserve_mask[py, px]:
                                    cx = self._canvas_x + px * self.zoom + self.zoom // 2
                                    cy = self._canvas_y + py * self.zoom + self.zoom // 2
                                    r = max(2, self.zoom // 4)
                                    pygame.draw.circle(surface, (0, 0, 0), (cx, cy), r + 1)
                                    pygame.draw.circle(surface, (0, 255, 100), (cx, cy), r)

                    # Anchor1 crosshair (red)
                    ax = self._canvas_x + part.anchor_x * self.zoom + self.zoom // 2
                    ay = self._canvas_y + part.anchor_y * self.zoom + self.zoom // 2
                    pygame.draw.line(surface, self.COLOR_ANCHOR, (ax - 6, ay), (ax + 6, ay), 2)
                    pygame.draw.line(surface, self.COLOR_ANCHOR, (ax, ay - 6), (ax, ay + 6), 2)
                    # Anchor2 crosshair (blue)
                    if part.anchor2_x is not None and part.anchor2_y is not None:
                        a2x = self._canvas_x + part.anchor2_x * self.zoom + self.zoom // 2
                        a2y = self._canvas_y + part.anchor2_y * self.zoom + self.zoom // 2
                        pygame.draw.line(surface, (80, 150, 255), (a2x - 6, a2y), (a2x + 6, a2y), 2)
                        pygame.draw.line(surface, (80, 150, 255), (a2x, a2y - 6), (a2x, a2y + 6), 2)
                        # Line between anchors
                        pygame.draw.line(surface, (150, 150, 80), (ax, ay), (a2x, a2y), 1)

                    # Brush size cursor (white outline square under mouse)
                    if self.brush_size > 1 and self.current_tool in (
                            self.TOOL_PENCIL, self.TOOL_ERASER, self.TOOL_LIGHT, self.TOOL_DARK):
                        mx, my = pygame.mouse.get_pos()
                        cpx, cpy = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
                        if 0 <= cpx < pw and 0 <= cpy < ph:
                            r = self.brush_size // 2
                            bx0 = self._canvas_x + (cpx - r) * self.zoom
                            by0 = self._canvas_y + (cpy - r) * self.zoom
                            bsz = self.brush_size * self.zoom
                            pygame.draw.rect(surface, (255, 255, 255),
                                             (bx0, by0, bsz, bsz), 1)

    def handle_click(self, mx: int, my: int, parts: list, bones_dict: dict) -> bool:
        if not pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h).collidepoint(mx, my):
            return False

        # Commit name edit if clicking elsewhere
        if self._editing_name:
            self._commit_name(parts)

        # Part list
        for rect, idx in self._part_list_rects:
            if rect.collidepoint(mx, my):
                self.select_part(idx, parts)
                return True

        # Action buttons
        if len(self._action_btn_rects) >= 3:
            if self._action_btn_rects[0].collidepoint(mx, my):
                name = self._unique_name(f"part_{len(parts)}", parts)
                parts.append(SkeletonPart(name, "root", 8, 8))
                self.select_part(len(parts) - 1, parts)
                return True
            if self._action_btn_rects[1].collidepoint(mx, my) and 0 <= self.current_part_idx < len(parts):
                parts.pop(self.current_part_idx)
                if self.current_part_idx >= len(parts):
                    self.current_part_idx = len(parts) - 1
                self._sync_canvas(parts)
                return True
            if self._action_btn_rects[2].collidepoint(mx, my) and 0 <= self.current_part_idx < len(parts):
                src = parts[self.current_part_idx]
                dup = SkeletonPart(self._unique_name(src.name + "_copy", parts), src.bone_name,
                                   src.pixels.shape[1], src.pixels.shape[0])
                dup.pixels = src.pixels.copy()
                dup.anchor_x = src.anchor_x
                dup.anchor_y = src.anchor_y
                dup.anchor2_x = src.anchor2_x
                dup.anchor2_y = src.anchor2_y
                dup.z_order = src.z_order
                dup.render_scale = src.render_scale
                dup.preserve_mask = src.preserve_mask.copy()
                parts.append(dup)
                self.select_part(len(parts) - 1, parts)
                return True

        # Name field click → start editing
        if self._name_rect and self._name_rect.collidepoint(mx, my):
            if 0 <= self.current_part_idx < len(parts):
                self._editing_name = True
                self._name_text = parts[self.current_part_idx].name
            return True

        # Bone cycle button
        if self._bone_btn_rect and self._bone_btn_rect.collidepoint(mx, my):
            if 0 <= self.current_part_idx < len(parts):
                part = parts[self.current_part_idx]
                bone_names = list(bones_dict.keys())
                if bone_names:
                    try:
                        idx = bone_names.index(part.bone_name)
                        part.bone_name = bone_names[(idx + 1) % len(bone_names)]
                    except ValueError:
                        part.bone_name = bone_names[0]
                return True

        # Anchor2 toggle button
        if self._anchor2_btn_rect and self._anchor2_btn_rect.collidepoint(mx, my):
            if 0 <= self.current_part_idx < len(parts):
                part = parts[self.current_part_idx]
                if part.anchor2_x is not None:
                    part.anchor2_x = None
                    part.anchor2_y = None
                else:
                    ph, pw = part.pixels.shape
                    part.anchor2_x = min(pw - 1, part.anchor_x + pw // 2)
                    part.anchor2_y = part.anchor_y
                return True

        # Z-order buttons
        if self._zorder_minus_rect and self._zorder_minus_rect.collidepoint(mx, my):
            if 0 <= self.current_part_idx < len(parts):
                parts[self.current_part_idx].z_order -= 1
                return True
        if self._zorder_plus_rect and self._zorder_plus_rect.collidepoint(mx, my):
            if 0 <= self.current_part_idx < len(parts):
                parts[self.current_part_idx].z_order += 1
                return True

        # Size buttons
        for rect, label in self._size_btn_rects:
            if rect.collidepoint(mx, my):
                if 0 <= self.current_part_idx < len(parts):
                    part = parts[self.current_part_idx]
                    ph, pw = part.pixels.shape
                    if label == "W-" and pw > 1:
                        part.resize(pw - 1, ph)
                    elif label == "W+":
                        part.resize(pw + 1, ph)
                    elif label == "H-" and ph > 1:
                        part.resize(pw, ph - 1)
                    elif label == "H+":
                        part.resize(pw, ph + 1)
                    self._sync_canvas(parts)
                return True

        # Scale buttons
        for rect, sv in getattr(self, '_scale_btn_rects', []):
            if rect.collidepoint(mx, my):
                if 0 <= self.current_part_idx < len(parts):
                    self._change_render_scale(parts[self.current_part_idx], sv, parts)
                return True

        # Tool buttons
        for rect, tool_id in self._tool_btn_rects:
            if rect.collidepoint(mx, my):
                self.current_tool = tool_id
                return True

        # Brush size buttons
        for sz, rect in getattr(self, '_brush_btn_rects', {}).items():
            if rect.collidepoint(mx, my):
                self.brush_size = sz
                return True

        # Symmetry buttons
        for key, rect in getattr(self, '_mirror_btn_rects', {}).items():
            if rect.collidepoint(mx, my):
                if key == 'x':
                    self.mirror_x = not self.mirror_x
                else:
                    self.mirror_y = not self.mirror_y
                return True

        # Shift buttons
        for direction, rect in getattr(self, '_shift_btn_rects', {}).items():
            if rect.collidepoint(mx, my):
                self._shift_pixels(direction, parts)
                return True

        # Flip buttons
        for key, rect in getattr(self, '_flip_btn_rects', {}).items():
            if rect.collidepoint(mx, my):
                self._flip_pixels(key, parts)
                return True

        # Palette click
        if 0 <= self.current_part_idx < len(parts):
            pal_x = self.panel_x + (self.panel_w - 190) + 5
            sw = self._pal_sw
            cols = self._pal_cols
            for i in range(256):
                row = i // cols
                col = i % cols
                px = pal_x + col * (sw + 1)
                py = self._pal_y + row * (sw + 1)
                rect = pygame.Rect(px, py, sw, sw)
                if rect.collidepoint(mx, my):
                    self.current_color = i
                    return True

        # Canvas click
        if self.canvas and 0 <= self.current_part_idx < len(parts):
            px, py = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
            if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                self._drag_mode = 'canvas'
                self._preserve_first_click = True
                self._do_draw(px, py, parts)
                return True

        return True  # consume click inside panel

    def handle_right_click(self, mx: int, my: int, parts: list, mods: int = 0) -> bool:
        """Right-click on canvas = set anchor1. Shift+right-click = set anchor2."""
        if not self.canvas or not (0 <= self.current_part_idx < len(parts)):
            return False
        px, py = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
        if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
            part = parts[self.current_part_idx]
            if mods & pygame.KMOD_SHIFT:
                part.anchor2_x = px
                part.anchor2_y = py
            else:
                part.anchor_x = px
                part.anchor_y = py
            return True
        return False

    def handle_drag(self, mx: int, my: int, parts: list):
        if self._drag_mode != 'canvas' or not self.canvas:
            return
        px, py = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
        if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
            self._do_draw(px, py, parts)

    def handle_drag_end(self, parts: list):
        if self._drag_mode == 'canvas':
            self._sync_part_from_canvas(parts)
        self._drag_mode = 'none'

    def handle_scroll(self, direction: int, parts: list) -> bool:
        max_scroll = max(0, len(parts) - 10)
        if direction > 0:
            self.part_scroll = max(0, self.part_scroll - 1)
        else:
            self.part_scroll = min(max_scroll, self.part_scroll + 1)
        return True

    def handle_key(self, event) -> bool:
        """Handle key events for name editing. Returns True if consumed."""
        if not self._editing_name:
            return False
        if event.key == pygame.K_RETURN or event.key == pygame.K_ESCAPE:
            # Commit is done on next click or here
            return True
        elif event.key == pygame.K_BACKSPACE:
            self._name_text = self._name_text[:-1]
            return True
        elif event.unicode and event.unicode.isprintable():
            self._name_text += event.unicode
            return True
        return False

    @staticmethod
    def _unique_name(name: str, parts: list) -> str:
        """I binding trovano le parti per nome: due nomi uguali si confondono."""
        taken = {p.name for p in parts}
        if name not in taken:
            return name
        n = 2
        while f"{name}_{n}" in taken:
            n += 1
        return f"{name}_{n}"

    def _commit_name(self, parts: list):
        """Commit the name edit to the current part."""
        if self._editing_name and 0 <= self.current_part_idx < len(parts):
            name = self._name_text.strip()
            part = parts[self.current_part_idx]
            if name and name != part.name:
                part.name = self._unique_name(name, parts)
        self._editing_name = False
        self._name_text = ""

    def _shift_pixels(self, direction: str, parts: list):
        """Shift (wrap) part pixels by 1 pixel in the given direction."""
        if not (0 <= self.current_part_idx < len(parts)):
            return
        part = parts[self.current_part_idx]
        if direction == 'left':
            part.pixels = np.roll(part.pixels, -1, axis=1)
        elif direction == 'right':
            part.pixels = np.roll(part.pixels, 1, axis=1)
        elif direction == 'up':
            part.pixels = np.roll(part.pixels, -1, axis=0)
        elif direction == 'down':
            part.pixels = np.roll(part.pixels, 1, axis=0)
        self._sync_canvas(parts)

    def _change_render_scale(self, part, new_scale: int, parts: list):
        """Change render scale, resizing pixels and anchors proportionally."""
        old_scale = getattr(part, 'render_scale', 1)
        if new_scale == old_scale:
            return
        ph, pw = part.pixels.shape
        # Compute world-size (what the part covers at output resolution)
        world_w = pw / old_scale
        world_h = ph / old_scale
        # New pixel dimensions
        new_pw = int(round(world_w * new_scale))
        new_ph = int(round(world_h * new_scale))
        new_pw = max(1, new_pw)
        new_ph = max(1, new_ph)
        # Scale pixels using nearest-neighbor
        old_pixels = part.pixels
        new_pixels = np.full((new_ph, new_pw), self.TRANSPARENT, dtype=np.uint8)
        for y in range(new_ph):
            for x in range(new_pw):
                src_x = int(x * old_scale / new_scale)
                src_y = int(y * old_scale / new_scale)
                if 0 <= src_x < pw and 0 <= src_y < ph:
                    new_pixels[y, x] = old_pixels[src_y, src_x]
        part.pixels = new_pixels
        # Scale preserve mask
        old_mask = part.preserve_mask
        new_mask = np.zeros((new_ph, new_pw), dtype=np.bool_)
        for y in range(new_ph):
            for x in range(new_pw):
                src_x = int(x * old_scale / new_scale)
                src_y = int(y * old_scale / new_scale)
                if 0 <= src_x < old_mask.shape[1] and 0 <= src_y < old_mask.shape[0]:
                    new_mask[y, x] = old_mask[src_y, src_x]
        part.preserve_mask = new_mask
        # Scale anchors
        ratio = new_scale / old_scale
        part.anchor_x = int(round(part.anchor_x * ratio))
        part.anchor_y = int(round(part.anchor_y * ratio))
        if part.anchor2_x is not None:
            part.anchor2_x = int(round(part.anchor2_x * ratio))
            part.anchor2_y = int(round(part.anchor2_y * ratio))
        part.render_scale = new_scale
        self._sync_canvas(parts)

    def _flip_pixels(self, direction: str, parts: list):
        """Flip part pixels horizontally or vertically."""
        if not (0 <= self.current_part_idx < len(parts)):
            return
        part = parts[self.current_part_idx]
        if direction == 'fliph':
            part.pixels = np.fliplr(part.pixels)
            ph, pw = part.pixels.shape
            part.anchor_x = pw - 1 - part.anchor_x
            if part.anchor2_x is not None:
                part.anchor2_x = pw - 1 - part.anchor2_x
        elif direction == 'flipv':
            part.pixels = np.flipud(part.pixels)
            ph, pw = part.pixels.shape
            part.anchor_y = ph - 1 - part.anchor_y
            if part.anchor2_y is not None:
                part.anchor2_y = ph - 1 - part.anchor2_y
        self._sync_canvas(parts)

    def _brush_positions(self, px, py):
        """Yield (x, y) positions for current brush size, clamped to canvas."""
        if self.brush_size <= 1:
            yield px, py
        else:
            r = self.brush_size // 2
            cw, ch = self.canvas.width, self.canvas.height
            for dy in range(-r, -r + self.brush_size):
                for dx in range(-r, -r + self.brush_size):
                    bx, by = px + dx, py + dy
                    if 0 <= bx < cw and 0 <= by < ch:
                        yield bx, by

    def _with_mirrors(self, positions) -> list:
        """Aggiunge le posizioni simmetriche. Ognuna compare una volta sola:
        Light e Dark non devono schiarire due volte i pixel sull'asse."""
        w, h = self.canvas.width, self.canvas.height
        result = list(positions)
        if self.mirror_x:
            result += [(w - 1 - x, y) for x, y in result]
        if self.mirror_y:
            result += [(x, h - 1 - y) for x, y in result]
        return list(dict.fromkeys(result))

    def _do_draw(self, px: int, py: int, parts: list):
        if not self.canvas:
            return
        if self.current_tool == self.TOOL_PENCIL:
            for bx, by in self._with_mirrors(self._brush_positions(px, py)):
                self.canvas.set_pixel(bx, by, self.current_color)
        elif self.current_tool == self.TOOL_ERASER:
            for bx, by in self._with_mirrors(self._brush_positions(px, py)):
                self.canvas.set_pixel(bx, by, self.TRANSPARENT)
        elif self.current_tool == self.TOOL_FILL:
            for bx, by in self._with_mirrors([(px, py)]):
                self.canvas.fill(bx, by, self.current_color)
        elif self.current_tool == self.TOOL_EYEDROP:
            c = self.canvas.get_pixel(px, py)
            if c >= 0:
                self.current_color = c
            self.current_tool = self.TOOL_PENCIL
        elif self.current_tool in (self.TOOL_LIGHT, self.TOOL_DARK):
            lut = self._shade_lut_light if self.current_tool == self.TOOL_LIGHT else self._shade_lut_dark
            if lut is not None:
                for bx, by in self._with_mirrors(self._brush_positions(px, py)):
                    c = self.canvas.get_pixel(bx, by)
                    if c >= 0 and c != self.TRANSPARENT:
                        self.canvas.set_pixel(bx, by, lut[c])
        elif self.current_tool == self.TOOL_PRESERVE:
            if 0 <= self.current_part_idx < len(parts):
                part = parts[self.current_part_idx]
                if 0 <= py < part.preserve_mask.shape[0] and 0 <= px < part.preserve_mask.shape[1]:
                    if getattr(self, '_preserve_first_click', False):
                        self._preserve_paint_value = not part.preserve_mask[py, px]
                        self._preserve_first_click = False
                    for bx, by in self._with_mirrors([(px, py)]):
                        part.preserve_mask[by, bx] = self._preserve_paint_value
            return  # don't sync canvas for preserve tool
        self._sync_part_from_canvas(parts)

    def _build_shade_luts(self, palette_colors):
        """Build lighten/darken lookup tables from current palette."""
        import colorsys
        n = min(len(palette_colors), 256)
        hsv = []
        for i in range(n):
            r, g, b = palette_colors[i]
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hsv.append((h, s, v, r, g, b))
        while len(hsv) < 256:
            hsv.append((0.0, 0.0, 0.0, 0, 0, 0))

        step = 0.08
        light = list(range(256))
        dark = list(range(256))

        for i in range(n):
            h_i, s_i, v_i, r_i, g_i, b_i = hsv[i]
            v_light = min(1.0, v_i + step)
            v_dark = max(0.0, v_i - step)
            s_light = max(0.0, s_i - step * 0.5)

            tr_l, tg_l, tb_l = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_light, v_light)]
            tr_d, tg_d, tb_d = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_i, v_dark)]

            best_l_dist = 1e9
            best_d_dist = 1e9
            best_l = i
            best_d = i
            lum_i = 0.299 * r_i + 0.587 * g_i + 0.114 * b_i

            for j in range(n):
                if j == i:
                    continue
                h_j, s_j, v_j, r_j, g_j, b_j = hsv[j]
                lum_j = 0.299 * r_j + 0.587 * g_j + 0.114 * b_j
                if lum_j > lum_i + 1:
                    d = (r_j - tr_l) ** 2 + (g_j - tg_l) ** 2 + (b_j - tb_l) ** 2
                    if d < best_l_dist:
                        best_l_dist = d
                        best_l = j
                if lum_j < lum_i - 1:
                    d = (r_j - tr_d) ** 2 + (g_j - tg_d) ** 2 + (b_j - tb_d) ** 2
                    if d < best_d_dist:
                        best_d_dist = d
                        best_d = j
            light[i] = best_l
            dark[i] = best_d

        self._shade_lut_light = light
        self._shade_lut_dark = dark
        self._shade_palette_id = id(palette_colors)

    def _ensure_shade_luts(self, palette_colors):
        if self._shade_palette_id != id(palette_colors):
            self._build_shade_luts(palette_colors)
