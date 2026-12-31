"""Interactive bone editor panel for the skeleton animation editor."""

import math
import pygame
from typing import Optional, Tuple, List


class BoneEditor:
    """Renders skeleton on a zoomable canvas, allows bone selection and rotation."""

    COLOR_BG = (30, 30, 35)
    COLOR_GRID = (50, 50, 55)
    COLOR_BONE = (180, 180, 180)
    COLOR_BONE_SEL = (255, 255, 80)
    COLOR_JOINT = (100, 200, 255)
    COLOR_ORIGIN = (255, 80, 80)
    COLOR_FRAME_BORDER = (80, 80, 80)
    COLOR_PART_GHOST = 120  # alpha for part overlay

    ZOOM_LEVELS = [2, 3, 4, 6, 8, 10, 12, 15, 18, 22]
    TITLE_H = 22  # reserved height for title bar

    def __init__(self, x: int, y: int, w: int, h: int):
        self.panel_x = x
        self.panel_y = y
        self.panel_w = w
        self.panel_h = h

        self.zoom = 10
        self.selected_bone = None  # bone name
        self.dragging_bone = False
        self.drag_length = False  # Ctrl+drag = adjust length
        self.drag_scale = False   # Shift+drag = scorcio

        # View offset in world units (allows panning / cursor-centered zoom)
        self.view_offset_x = 0.0
        self.view_offset_y = 0.0

        self.font_small = pygame.font.Font(None, 18)
        self.font_label = pygame.font.Font(None, 22)

        # Flip state (set per-frame by render)
        self._flip_h = False
        self._sprite_w = 0

    def _world_to_screen(self, wx: float, wy: float, origin_x: float, origin_y: float) -> Tuple[int, int]:
        """Convert world (sprite) coords to screen coords."""
        if self._flip_h:
            wx = self._sprite_w - wx
        cx = self.panel_x + self.panel_w // 2
        cy = self.panel_y + self.TITLE_H + (self.panel_h - self.TITLE_H) // 2
        sx = cx + (wx - origin_x + self.view_offset_x) * self.zoom
        sy = cy + (wy - origin_y + self.view_offset_y) * self.zoom
        return int(sx), int(sy)

    def _screen_to_world(self, sx: int, sy: int, origin_x: float, origin_y: float) -> Tuple[float, float]:
        """Convert screen coords to world (sprite) coords."""
        cx = self.panel_x + self.panel_w // 2
        cy = self.panel_y + self.TITLE_H + (self.panel_h - self.TITLE_H) // 2
        wx = (sx - cx) / self.zoom + origin_x - self.view_offset_x
        wy = (sy - cy) / self.zoom + origin_y - self.view_offset_y
        if self._flip_h:
            wx = self._sprite_w - wx
        return wx, wy

    def render(self, surface: pygame.Surface, project, palette_colors: list, flip_h: bool = False,
               bindings=None):
        """Render the skeleton canvas with bones, parts, and grid.
        bindings: parti usate dall'animazione corrente (None = tutte)."""
        self._flip_h = flip_h
        self._sprite_w = project.sprite_w
        # Background
        panel_rect = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        pygame.draw.rect(surface, self.COLOR_BG, panel_rect)
        pygame.draw.rect(surface, self.COLOR_FRAME_BORDER, panel_rect, 1)

        # Clip everything below title bar
        canvas_rect = pygame.Rect(self.panel_x + 1, self.panel_y + self.TITLE_H,
                                   self.panel_w - 2, self.panel_h - self.TITLE_H - 1)
        surface.set_clip(canvas_rect)

        sk = project.skeleton
        ox, oy = project.origin_x, project.origin_y

        # Grid (sprite frame boundary)
        sx0, sy0 = self._world_to_screen(0, 0, ox, oy)
        sx1, sy1 = self._world_to_screen(project.sprite_w, project.sprite_h, ox, oy)
        frame_rect = pygame.Rect(sx0, sy0, sx1 - sx0, sy1 - sy0)
        pygame.draw.rect(surface, self.COLOR_FRAME_BORDER, frame_rect, 1)

        # Grid lines
        for gx in range(0, project.sprite_w + 1, 8):
            lx, _ = self._world_to_screen(gx, 0, ox, oy)
            if self.panel_x <= lx <= self.panel_x + self.panel_w:
                pygame.draw.line(surface, self.COLOR_GRID, (lx, sy0), (lx, sy1), 1)
        for gy in range(0, project.sprite_h + 1, 8):
            _, ly = self._world_to_screen(0, gy, ox, oy)
            if self.panel_y + self.TITLE_H <= ly <= self.panel_y + self.panel_h:
                pygame.draw.line(surface, self.COLOR_GRID, (sx0, ly), (sx1, ly), 1)

        # Origin crosshair
        ocx, ocy = self._world_to_screen(ox, oy, ox, oy)
        pygame.draw.line(surface, self.COLOR_ORIGIN, (ocx - 8, ocy), (ocx + 8, ocy), 1)
        pygame.draw.line(surface, self.COLOR_ORIGIN, (ocx, ocy - 8), (ocx, ocy + 8), 1)

        # Parts (semi-transparent preview)
        self._render_parts_preview(surface, project, palette_colors, bindings)

        # Bones
        eff_ox = ox + project.current_off_x
        eff_oy = oy + project.current_off_y
        sk.resolve(eff_ox, eff_oy)
        for bone in sk.get_ordered_bones():
            if bone.length <= 0:
                continue
            bx, by = self._world_to_screen(bone.world_x, bone.world_y, ox, oy)
            ex, ey = bone.endpoint()
            esx, esy = self._world_to_screen(ex, ey, ox, oy)
            is_sel = bone.name == self.selected_bone
            color = self.COLOR_BONE_SEL if is_sel else self.COLOR_BONE
            width = 3 if is_sel else 2
            pygame.draw.line(surface, color, (bx, by), (esx, esy), width)
            pygame.draw.circle(surface, self.COLOR_JOINT, (bx, by), 4)
            pygame.draw.circle(surface, color, (esx, esy), 3)
            # Label
            lbl = self.font_small.render(bone.name, True, (150, 150, 150))
            surface.blit(lbl, (esx + 5, esy - 6))

        # Remove clip
        surface.set_clip(None)

        # Title (drawn on top, outside clip)
        title_bg = pygame.Rect(self.panel_x + 1, self.panel_y + 1, self.panel_w - 2, self.TITLE_H - 1)
        pygame.draw.rect(surface, self.COLOR_BG, title_bg)
        title = self.font_label.render(f"Scheletro (zoom {self.zoom}x)", True, (200, 200, 200))
        surface.blit(title, (self.panel_x + 5, self.panel_y + 3))

    def _render_parts_preview(self, surface: pygame.Surface, project, palette_colors: list,
                              bindings=None):
        """Render composited parts as semi-transparent preview using current bone state."""
        if not palette_colors or not project.parts:
            return
        frame = project.render_current_pose(palette_colors, bindings)
        ox, oy = project.origin_x, project.origin_y
        h, w = frame.shape
        for py in range(h):
            for px in range(w):
                c = frame[py, px]
                if c != 0xFF and c < len(palette_colors):
                    sx, sy = self._world_to_screen(px + 0.5, py + 0.5, ox, oy)
                    rect = pygame.Rect(sx - self.zoom // 2, sy - self.zoom // 2,
                                       self.zoom, self.zoom)
                    color = palette_colors[c]
                    ps = pygame.Surface((self.zoom, self.zoom), pygame.SRCALPHA)
                    ps.fill((*color, self.COLOR_PART_GHOST))
                    surface.blit(ps, rect)

    def handle_click(self, mx: int, my: int, project, mods: int = 0) -> bool:
        """Handle left click on skeleton canvas. Returns True if consumed."""
        if not pygame.Rect(self.panel_x, self.panel_y + self.TITLE_H,
                           self.panel_w, self.panel_h - self.TITLE_H).collidepoint(mx, my):
            return False

        sk = project.skeleton
        # La vista è centrata sull'origine del progetto, come in render():
        # l'offset del keyframe sposta le ossa, non la vista
        ox, oy = project.origin_x, project.origin_y
        sk.resolve(ox + project.current_off_x, oy + project.current_off_y)

        # Find closest bone endpoint
        best_bone = None
        best_dist = 15  # pixel threshold
        for bone in sk.get_ordered_bones():
            if bone.length <= 0:
                continue
            ex, ey = bone.endpoint()
            esx, esy = self._world_to_screen(ex, ey, ox, oy)
            d = math.hypot(mx - esx, my - esy)
            if d < best_dist:
                best_dist = d
                best_bone = bone

        if best_bone:
            self.selected_bone = best_bone.name
            self.dragging_bone = True
            self.drag_length = bool(mods & pygame.KMOD_CTRL)
            self.drag_scale = bool(mods & pygame.KMOD_SHIFT)
            return True

        # Check bone lines
        best_bone = None
        best_dist = 10
        for bone in sk.get_ordered_bones():
            if bone.length <= 0:
                continue
            bx, by = self._world_to_screen(bone.world_x, bone.world_y, ox, oy)
            ex, ey = bone.endpoint()
            esx, esy = self._world_to_screen(ex, ey, ox, oy)
            d = self._point_line_dist(mx, my, bx, by, esx, esy)
            if d < best_dist:
                best_dist = d
                best_bone = bone

        if best_bone:
            self.selected_bone = best_bone.name
            return True

        self.selected_bone = None
        return True

    def handle_drag(self, mx: int, my: int, project) -> bool:
        """Handle drag to rotate/resize selected bone."""
        if not self.dragging_bone or not self.selected_bone:
            return False
        sk = project.skeleton
        if self.selected_bone not in sk.bones:
            return False
        bone = sk.bones[self.selected_bone]
        ox, oy = project.origin_x, project.origin_y     # vista, come in render()
        wx, wy = self._screen_to_world(mx, my, ox, oy)

        if self.drag_length:
            # Adjust length
            dx = wx - bone.world_x
            dy = wy - bone.world_y
            bone.length = max(1, math.hypot(dx, dy) / bone.scale)
        elif self.drag_scale and bone.length > 0:
            # Scorcio: la direzione resta quella, cambia quanto l'osso appare lungo
            reach = ((wx - bone.world_x) * math.cos(bone.world_angle) +
                     (wy - bone.world_y) * math.sin(bone.world_angle))
            bone.scale = round(max(0.1, min(2.0, reach / bone.length)), 2)
        else:
            # Adjust angle
            dx = wx - bone.world_x
            dy = wy - bone.world_y
            new_world_angle = math.atan2(dy, dx)
            parent_world_angle = bone.parent.world_angle if bone.parent else 0
            bone.angle = new_world_angle - parent_world_angle

        sk.resolve(ox + project.current_off_x, oy + project.current_off_y)
        return True

    def handle_drag_end(self):
        self.dragging_bone = False

    def handle_scroll(self, direction: int, mx: int, my: int) -> bool:
        if not pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h).collidepoint(mx, my):
            return False

        old_zoom = self.zoom
        idx = self.ZOOM_LEVELS.index(self.zoom) if self.zoom in self.ZOOM_LEVELS else 4
        if direction > 0:
            idx = min(len(self.ZOOM_LEVELS) - 1, idx + 1)
        else:
            idx = max(0, idx - 1)
        new_zoom = self.ZOOM_LEVELS[idx]

        if new_zoom != old_zoom:
            # Center zoom on mouse cursor
            cx = self.panel_x + self.panel_w // 2
            cy = self.panel_y + self.TITLE_H + (self.panel_h - self.TITLE_H) // 2
            # Adjust view offset so world point under cursor stays fixed
            self.view_offset_x += (mx - cx) * (1.0 / new_zoom - 1.0 / old_zoom)
            self.view_offset_y += (my - cy) * (1.0 / new_zoom - 1.0 / old_zoom)
            self.zoom = new_zoom

        return True

    @staticmethod
    def _point_line_dist(px, py, x1, y1, x2, y2) -> float:
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return math.hypot(px - x1, py - y1)
        t = max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(px - proj_x, py - proj_y)
