"""Timeline editor panel: keyframe editing and playback."""

import pygame
import math
from typing import Optional, Dict


class TimelineEditor:
    """Keyframe timeline with scrubber and playback controls."""

    COLOR_BG = (30, 30, 35)
    COLOR_TEXT = (200, 200, 200)
    COLOR_TRACK = (50, 50, 55)
    COLOR_SCRUBBER = (255, 100, 100)
    COLOR_KEYFRAME = (255, 220, 60)
    COLOR_KF_SELECTED = (100, 255, 100)

    def __init__(self, x: int, y: int, w: int, h: int):
        self.panel_x = x
        self.panel_y = y
        self.panel_w = w
        self.panel_h = h

        self.current_frame = 0
        self.playing = False
        self.play_timer = 0.0

        self.font_small = pygame.font.Font(None, 18)
        self.font_label = pygame.font.Font(None, 22)
        self.font_btn = pygame.font.Font(None, 24)

        self._track_x = 0
        self._track_y = 0
        self._track_w = 0
        self._frame_w = 24  # pixels per frame in timeline
        self._btn_rects = {}
        self._dragging_scrubber = False
        self._scroll_offset = 0

    def render(self, surface: pygame.Surface, animation, skeleton):
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        pygame.draw.rect(surface, self.COLOR_BG, panel)
        pygame.draw.rect(surface, (80, 80, 80), panel, 1)

        if animation is None:
            t = self.font_label.render("Nessuna animazione selezionata", True, (100, 100, 100))
            surface.blit(t, (self.panel_x + 10, self.panel_y + 10))
            return

        title = self.font_label.render(
            f"Timeline: {animation.name} ({animation.total_frames}f @ {animation.fps}fps)",
            True, self.COLOR_TEXT)
        surface.blit(title, (self.panel_x + 5, self.panel_y + 3))

        # Controls row
        ctrl_y = self.panel_y + 24
        self._btn_rects = {}
        btn_defs = [
            ("Play" if not self.playing else "Stop", (60, 120, 60) if not self.playing else (120, 60, 60)),
            ("+ KF", (60, 80, 120)),
            ("- KF", (120, 60, 60)),
            ("F-", (80, 80, 80)),
            ("F+", (80, 80, 80)),
            ("Frames-", (60, 60, 80)),
            ("Frames+", (60, 60, 80)),
            ("FPS-", (60, 60, 80)),
            ("FPS+", (60, 60, 80)),
        ]
        bx = self.panel_x + 5
        for label, color in btn_defs:
            bw = max(45, self.font_small.size(label)[0] + 12)
            rect = pygame.Rect(bx, ctrl_y, bw, 20)
            self._btn_rects[label] = rect
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))
            bx += bw + 3

        # Frame counter
        fc = self.font_label.render(f"Frame: {self.current_frame + 1}/{animation.total_frames}", True, (255, 255, 200))
        surface.blit(fc, (bx + 10, ctrl_y + 2))

        # Timeline track
        track_y = ctrl_y + 30
        self._track_x = self.panel_x + 5
        self._track_y = track_y
        self._track_w = self.panel_w - 10
        visible_frames = self._track_w // self._frame_w

        # Track background
        track_rect = pygame.Rect(self._track_x, track_y, self._track_w, 40)
        pygame.draw.rect(surface, self.COLOR_TRACK, track_rect)
        pygame.draw.rect(surface, (80, 80, 80), track_rect, 1)

        # Frame markers
        for i in range(animation.total_frames):
            fx = self._track_x + (i - self._scroll_offset) * self._frame_w
            if fx < self._track_x or fx > self._track_x + self._track_w:
                continue
            # Tick
            pygame.draw.line(surface, (80, 80, 80), (fx, track_y), (fx, track_y + 40), 1)
            # Number
            if i % 4 == 0 or animation.total_frames <= 16:
                num = self.font_small.render(str(i + 1), True, (120, 120, 120))
                surface.blit(num, (fx + 2, track_y + 28))

        # Keyframe diamonds
        for kf in animation.keyframes:
            fx = self._track_x + (kf.frame_index - self._scroll_offset) * self._frame_w + self._frame_w // 2
            if fx < self._track_x or fx > self._track_x + self._track_w:
                continue
            color = self.COLOR_KF_SELECTED if kf.frame_index == self.current_frame else self.COLOR_KEYFRAME
            diamond = [(fx, track_y + 8), (fx + 6, track_y + 16),
                       (fx, track_y + 24), (fx - 6, track_y + 16)]
            pygame.draw.polygon(surface, color, diamond)
            pygame.draw.polygon(surface, (0, 0, 0), diamond, 1)

        # Scrubber line
        sx = self._track_x + (self.current_frame - self._scroll_offset) * self._frame_w + self._frame_w // 2
        if self._track_x <= sx <= self._track_x + self._track_w:
            pygame.draw.line(surface, self.COLOR_SCRUBBER, (sx, track_y), (sx, track_y + 40), 2)
            pygame.draw.polygon(surface, self.COLOR_SCRUBBER,
                                [(sx - 5, track_y), (sx + 5, track_y), (sx, track_y + 6)])

        # Bone angles at current keyframe
        info_y = track_y + 48
        kf_at_current = None
        for kf in animation.keyframes:
            if kf.frame_index == self.current_frame:
                kf_at_current = kf
                break

        if kf_at_current and kf_at_current.bone_angles:
            lbl = self.font_small.render("Keyframe angoli:", True, (180, 180, 100))
            surface.blit(lbl, (self.panel_x + 5, info_y))
            info_y += 16
            for bone_name, angle in kf_at_current.bone_angles.items():
                deg = math.degrees(angle)
                a_lbl = self.font_small.render(f"  {bone_name}: {deg:.1f}\u00b0", True, (160, 160, 160))
                surface.blit(a_lbl, (self.panel_x + 5, info_y))
                info_y += 14
        else:
            hint = self.font_small.render("Nessun keyframe qui. Premi [+ KF] per aggiungere.", True, (100, 100, 100))
            surface.blit(hint, (self.panel_x + 5, info_y))

    def handle_click(self, mx: int, my: int, animation, skeleton) -> bool:
        if not pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h).collidepoint(mx, my):
            return False
        if animation is None:
            return True

        # Buttons
        for label, rect in self._btn_rects.items():
            if rect.collidepoint(mx, my):
                self._handle_button(label, animation, skeleton)
                return True

        # Track click = move scrubber
        track_rect = pygame.Rect(self._track_x, self._track_y, self._track_w, 40)
        if track_rect.collidepoint(mx, my):
            frame = (mx - self._track_x) // self._frame_w + self._scroll_offset
            self.current_frame = max(0, min(animation.total_frames - 1, frame))
            self._dragging_scrubber = True
            return True

        return True

    def handle_drag(self, mx: int, my: int, animation):
        if not self._dragging_scrubber or animation is None:
            return
        frame = (mx - self._track_x) // self._frame_w + self._scroll_offset
        self.current_frame = max(0, min(animation.total_frames - 1, frame))

    def handle_drag_end(self):
        self._dragging_scrubber = False

    def _handle_button(self, label: str, animation, skeleton):
        if label in ("Play", "Stop"):
            self.playing = not self.playing
            self.play_timer = 0.0
        elif label == "+ KF":
            # Capture current bone angles as keyframe
            angles = {}
            for bone_name, bone in skeleton.bones.items():
                if bone_name != "root":
                    angles[bone_name] = bone.angle
            animation.add_keyframe(self.current_frame, angles)
        elif label == "- KF":
            animation.remove_keyframe(self.current_frame)
        elif label == "F-":
            self.current_frame = max(0, self.current_frame - 1)
        elif label == "F+":
            self.current_frame = min(animation.total_frames - 1, self.current_frame + 1)
        elif label == "Frames-":
            animation.total_frames = max(1, animation.total_frames - 1)
            if self.current_frame >= animation.total_frames:
                self.current_frame = animation.total_frames - 1
        elif label == "Frames+":
            animation.total_frames += 1
        elif label == "FPS-":
            animation.fps = max(1, animation.fps - 1)
        elif label == "FPS+":
            animation.fps = min(30, animation.fps + 1)

    def update(self, dt: float, animation):
        """Advance playback."""
        if not self.playing or animation is None:
            return
        self.play_timer += dt
        frame_dur = 1.0 / max(1, animation.fps)
        if self.play_timer >= frame_dur:
            self.play_timer -= frame_dur
            self.current_frame += 1
            if self.current_frame >= animation.total_frames:
                if animation.loop:
                    self.current_frame = 0
                else:
                    self.current_frame = animation.total_frames - 1
                    self.playing = False

    def handle_scroll(self, direction: int, animation) -> bool:
        if animation is None:
            return False
        if direction > 0:
            self._scroll_offset = max(0, self._scroll_offset - 2)
        else:
            max_off = max(0, animation.total_frames - self._track_w // self._frame_w)
            self._scroll_offset = min(max_off, self._scroll_offset + 2)
        return True
