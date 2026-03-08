"""Part editor panel: draw small sprites attached to bones."""

import pygame
import numpy as np
from typing import Optional, Tuple, List

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, SkeletonPart


class PartEditor:
    """Panel for editing skeleton parts (small pixel art sprites)."""

    COLOR_BG = (30, 30, 35)
    COLOR_TEXT = (200, 200, 200)
    COLOR_ANCHOR = (255, 80, 80)
    TRANSPARENT = 0xFF

    TOOLS = ['Pencil', 'Eraser', 'Fill', 'Eyedrop']
    TOOL_PENCIL = 0
    TOOL_ERASER = 1
    TOOL_FILL = 2
    TOOL_EYEDROP = 3

    def __init__(self, x: int, y: int, w: int, h: int):
        self.panel_x = x
        self.panel_y = y
        self.panel_w = w
        self.panel_h = h

        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1
        self.zoom = 12
        self.canvas: Optional[DrawingCanvas] = None
        self.current_part_idx = -1
        self.part_scroll = 0

        self.font_small = pygame.font.Font(None, 18)
        self.font_label = pygame.font.Font(None, 22)
        self.font_btn = pygame.font.Font(None, 24)

        self._drag_mode = 'none'
        self._part_list_rects = []
        self._tool_btn_rects = []
        self._action_btn_rects = []
        self._bone_btn_rect = None
        self._canvas_x = 0
        self._canvas_y = 0

    def _sync_canvas(self, parts: list):
        if 0 <= self.current_part_idx < len(parts):
            part = parts[self.current_part_idx]
            ph, pw = part.pixels.shape
            self.zoom = max(4, min(16, 200 // max(pw, ph)))
            self.canvas = DrawingCanvas(pw, ph, zoom=self.zoom)
            self.canvas.load_data(part.pixels)
        else:
            self.canvas = None

    def _sync_part_from_canvas(self, parts: list):
        if self.canvas and 0 <= self.current_part_idx < len(parts):
            parts[self.current_part_idx].pixels = self.canvas.copy_data()

    def select_part(self, idx: int, parts: list):
        self._sync_part_from_canvas(parts)
        self.current_part_idx = idx
        self._sync_canvas(parts)

    def render(self, surface: pygame.Surface, parts: list, bones_dict: dict,
               palette_colors: list):
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        pygame.draw.rect(surface, self.COLOR_BG, panel)
        pygame.draw.rect(surface, (80, 80, 80), panel, 1)

        title = self.font_label.render("Parti", True, self.COLOR_TEXT)
        surface.blit(title, (self.panel_x + 5, self.panel_y + 3))

        # Part list
        list_y = self.panel_y + 24
        self._part_list_rects = []
        max_visible = 8
        for i in range(max_visible):
            idx = self.part_scroll + i
            if idx >= len(parts):
                break
            part = parts[idx]
            rect = pygame.Rect(self.panel_x + 5, list_y + i * 22, self.panel_w - 10, 20)
            self._part_list_rects.append((rect, idx))
            bg = (60, 80, 120) if idx == self.current_part_idx else (45, 45, 50)
            pygame.draw.rect(surface, bg, rect)
            lbl = f"{part.name} [{part.bone_name}] z:{part.z_order}"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            surface.blit(t, (rect.x + 4, rect.y + 3))

        # Add/Remove buttons
        btn_y = list_y + max_visible * 22 + 4
        btn_w = 35
        self._action_btn_rects = []
        for i, (label, color) in enumerate([
            ("+", (60, 120, 60)), ("-", (120, 60, 60)), ("Dup", (60, 80, 120)),
        ]):
            rect = pygame.Rect(self.panel_x + 5 + i * (btn_w + 3), btn_y, btn_w, 20)
            self._action_btn_rects.append(rect)
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        # Current part editor
        if 0 <= self.current_part_idx < len(parts):
            part = parts[self.current_part_idx]
            edit_y = btn_y + 30

            # Bone assignment
            bone_lbl = self.font_small.render(f"Bone: {part.bone_name}", True, self.COLOR_TEXT)
            surface.blit(bone_lbl, (self.panel_x + 5, edit_y))
            self._bone_btn_rect = pygame.Rect(self.panel_x + 5 + 120, edit_y - 2, 50, 18)
            pygame.draw.rect(surface, (60, 60, 80), self._bone_btn_rect)
            pygame.draw.rect(surface, (120, 120, 120), self._bone_btn_rect, 1)
            t = self.font_small.render("Cicla", True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=self._bone_btn_rect.center))

            # Z-order
            zo_lbl = self.font_small.render(f"Z: {part.z_order}", True, self.COLOR_TEXT)
            surface.blit(zo_lbl, (self.panel_x + 5 + 180, edit_y))

            # Size info
            ph, pw = part.pixels.shape
            sz_lbl = self.font_small.render(f"Dim: {pw}x{ph}  Anchor: ({part.anchor_x},{part.anchor_y})", True, self.COLOR_TEXT)
            surface.blit(sz_lbl, (self.panel_x + 5, edit_y + 20))

            # Canvas
            canvas_y = edit_y + 44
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
                    # Anchor crosshair
                    ax = self._canvas_x + part.anchor_x * self.zoom + self.zoom // 2
                    ay = self._canvas_y + part.anchor_y * self.zoom + self.zoom // 2
                    pygame.draw.line(surface, self.COLOR_ANCHOR, (ax - 6, ay), (ax + 6, ay), 2)
                    pygame.draw.line(surface, self.COLOR_ANCHOR, (ax, ay - 6), (ax, ay + 6), 2)

            # Tools
            tools_y = canvas_y + (ph if self.canvas else 8) * self.zoom + 10
            self._tool_btn_rects = []
            for i, name in enumerate(self.TOOLS):
                rect = pygame.Rect(self.panel_x + 5 + i * 55, tools_y, 52, 20)
                self._tool_btn_rects.append((rect, i))
                bg = (100, 150, 255) if i == self.current_tool else (60, 60, 60)
                pygame.draw.rect(surface, bg, rect)
                pygame.draw.rect(surface, (120, 120, 120), rect, 1)
                t = self.font_small.render(name, True, (255, 255, 255))
                surface.blit(t, t.get_rect(center=rect.center))

            # Mini palette (2 rows of 16)
            pal_y = tools_y + 26
            sw = 14
            for i in range(32):
                row = i // 16
                col = i % 16
                px = self.panel_x + 5 + col * (sw + 1)
                py = pal_y + row * (sw + 1)
                if i < len(palette_colors):
                    pygame.draw.rect(surface, palette_colors[i], (px, py, sw, sw))
                if i == self.current_color:
                    pygame.draw.rect(surface, (255, 255, 255), (px - 1, py - 1, sw + 2, sw + 2), 1)

    def handle_click(self, mx: int, my: int, parts: list, bones_dict: dict) -> bool:
        if not pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h).collidepoint(mx, my):
            return False

        # Part list
        for rect, idx in self._part_list_rects:
            if rect.collidepoint(mx, my):
                self.select_part(idx, parts)
                return True

        # Action buttons
        if len(self._action_btn_rects) >= 3:
            if self._action_btn_rects[0].collidepoint(mx, my):
                # Add part
                name = f"part_{len(parts)}"
                parts.append(SkeletonPart(name, "root", 8, 8))
                self.select_part(len(parts) - 1, parts)
                return True
            if self._action_btn_rects[1].collidepoint(mx, my) and 0 <= self.current_part_idx < len(parts):
                # Remove part
                parts.pop(self.current_part_idx)
                if self.current_part_idx >= len(parts):
                    self.current_part_idx = len(parts) - 1
                self._sync_canvas(parts)
                return True
            if self._action_btn_rects[2].collidepoint(mx, my) and 0 <= self.current_part_idx < len(parts):
                # Duplicate
                src = parts[self.current_part_idx]
                dup = SkeletonPart(src.name + "_copy", src.bone_name,
                                   src.pixels.shape[1], src.pixels.shape[0])
                dup.pixels = src.pixels.copy()
                dup.anchor_x = src.anchor_x
                dup.anchor_y = src.anchor_y
                dup.z_order = src.z_order
                parts.append(dup)
                self.select_part(len(parts) - 1, parts)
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

        # Tool buttons
        for rect, tool_id in self._tool_btn_rects:
            if rect.collidepoint(mx, my):
                self.current_tool = tool_id
                return True

        # Palette
        sw = 14
        part = parts[self.current_part_idx] if 0 <= self.current_part_idx < len(parts) else None
        if part and self.canvas:
            ph, pw = part.pixels.shape
            tools_y = self._canvas_y + ph * self.zoom + 10
            pal_y = tools_y + 26
            for i in range(32):
                row = i // 16
                col = i % 16
                px = self.panel_x + 5 + col * (sw + 1)
                py = pal_y + row * (sw + 1)
                rect = pygame.Rect(px, py, sw, sw)
                if rect.collidepoint(mx, my):
                    self.current_color = i
                    return True

        # Canvas click
        if self.canvas and 0 <= self.current_part_idx < len(parts):
            px, py = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
            if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                self._drag_mode = 'canvas'
                self._do_draw(px, py, parts)
                return True

        return True  # consume click inside panel

    def handle_right_click(self, mx: int, my: int, parts: list) -> bool:
        """Right-click on canvas = set anchor point."""
        if not self.canvas or not (0 <= self.current_part_idx < len(parts)):
            return False
        px, py = self.canvas.screen_to_pixel(mx, my, self._canvas_x, self._canvas_y)
        if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
            parts[self.current_part_idx].anchor_x = px
            parts[self.current_part_idx].anchor_y = py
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
        max_scroll = max(0, len(parts) - 8)
        if direction > 0:
            self.part_scroll = max(0, self.part_scroll - 1)
        else:
            self.part_scroll = min(max_scroll, self.part_scroll + 1)
        return True

    def _do_draw(self, px: int, py: int, parts: list):
        if not self.canvas:
            return
        if self.current_tool == self.TOOL_PENCIL:
            self.canvas.set_pixel(px, py, self.current_color)
        elif self.current_tool == self.TOOL_ERASER:
            self.canvas.set_pixel(px, py, self.TRANSPARENT)
        elif self.current_tool == self.TOOL_FILL:
            self.canvas.fill(px, py, self.current_color)
        elif self.current_tool == self.TOOL_EYEDROP:
            c = self.canvas.get_pixel(px, py)
            if c >= 0:
                self.current_color = c
            self.current_tool = self.TOOL_PENCIL
        self._sync_part_from_canvas(parts)
