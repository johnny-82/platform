"""Timeline editor panel: keyframe editing and playback."""

import pygame
import math
from typing import Optional, Dict


class TimelineEditor:
    """Keyframe timeline with scrubber and playback controls."""

    # Il gioco fa circa 18 passi al secondo e ogni frame dura un numero
    # intero di passi: 4, 3, 2 o 1. Altri valori verrebbero arrotondati.
    GAME_FPS = [4, 6, 9, 18]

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
        self._clipboard_angles = None  # copied keyframe bone angles
        self._clipboard_scales = {}
        self._clipboard_offset = (0.0, 0.0)  # copied keyframe offset
        self._ghost_picking = False  # True when waiting for user to click source KF
        self._dragging_loop_start = False
        self._dragging_loop_end = False
        self._effective_frame = 0  # expanded frame counter for playback

    def render(self, surface: pygame.Surface, animation, skeleton):
        panel = pygame.Rect(self.panel_x, self.panel_y, self.panel_w, self.panel_h)
        pygame.draw.rect(surface, self.COLOR_BG, panel)
        pygame.draw.rect(surface, (80, 80, 80), panel, 1)

        if animation is None:
            t = self.font_label.render("Nessuna animazione selezionata", True, (100, 100, 100))
            surface.blit(t, (self.panel_x + 10, self.panel_y + 10))
            return

        eff_total = animation.get_effective_total_frames()
        frames_str = f"{animation.total_frames}f"
        if eff_total != animation.total_frames:
            frames_str = f"{animation.total_frames}f (eff: {eff_total}f)"
        title = self.font_label.render(
            f"Timeline: {animation.name} ({frames_str} @ {animation.fps}fps)",
            True, self.COLOR_TEXT)
        surface.blit(title, (self.panel_x + 5, self.panel_y + 3))

        # Controls row
        ctrl_y = self.panel_y + 24
        self._btn_rects = {}
        skip_color = (60, 120, 100) if animation.skip_last_kf else (70, 70, 80)
        btn_defs = [
            ("Play" if not self.playing else "Stop", (60, 120, 60) if not self.playing else (120, 60, 60)),
            ("+ KF", (60, 80, 120)),
            ("- KF", (120, 60, 60)),
            ("<<", (80, 80, 80)),
            (">>", (80, 80, 80)),
            ("Frames-", (60, 60, 80)),
            ("Frames+", (60, 60, 80)),
            ("FPS-", (60, 60, 80)),
            ("FPS+", (60, 60, 80)),
            ("SkipLast", skip_color),
            ("Copia", (80, 70, 100)),
            ("Incolla", (80, 70, 100)),
            ("KF<", (70, 70, 80)),
            ("KF>", (70, 70, 80)),
            ("All<", (90, 70, 70)),
            ("All>", (90, 70, 70)),
            ("OX-", (70, 70, 90)),
            ("OX+", (70, 70, 90)),
            ("OY-", (70, 70, 90)),
            ("OY+", (70, 70, 90)),
            ("Swap L-R", (120, 90, 60)),
            ("Arti R>L", (120, 90, 60)),
            ("FlipH", (90, 80, 60)),
            ("FlipV", (90, 80, 60)),
            ("Ghost", (60, 140, 140) if self._ghost_picking else (60, 100, 120)),
            ("Loop[", (60, 100, 60) if animation.loop_start is not None else (70, 70, 80)),
            ("Loop]", (60, 100, 60) if animation.loop_end is not None else (70, 70, 80)),
            (f"Rx{animation.loop_count}", (100, 90, 40) if animation.has_loop_region() else (70, 70, 80)),
        ]
        bx = self.panel_x + 5
        row_y = ctrl_y
        max_x = self.panel_x + self.panel_w - 5
        for label, color in btn_defs:
            bw = max(45, self.font_small.size(label)[0] + 12)
            if bx + bw > max_x:
                bx = self.panel_x + 5
                row_y += 23
            rect = pygame.Rect(bx, row_y, bw, 20)
            self._btn_rects[label] = rect
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))
            bx += bw + 3

        # Frame counter
        fc_str = f"Frame: {self.current_frame + 1}/{animation.total_frames}"
        if self.playing and eff_total != animation.total_frames:
            fc_str += f" (eff: {self._effective_frame + 1}/{eff_total})"
        fc = self.font_label.render(fc_str, True, (255, 255, 200))
        surface.blit(fc, (bx + 10, row_y + 2))

        # Timeline track
        track_y = row_y + 30
        self._track_x = self.panel_x + 5
        self._track_y = track_y
        self._track_w = self.panel_w - 10
        visible_frames = self._track_w // self._frame_w

        # Track background
        track_rect = pygame.Rect(self._track_x, track_y, self._track_w, 40)
        pygame.draw.rect(surface, self.COLOR_TRACK, track_rect)
        pygame.draw.rect(surface, (80, 80, 80), track_rect, 1)

        # Loop region highlight
        if animation.loop_start is not None or animation.loop_end is not None:
            COLOR_LOOP_REGION = (50, 70, 40)
            COLOR_LOOP_MARKER = (120, 180, 80)
            ls = animation.loop_start if animation.loop_start is not None else 0
            le = animation.loop_end if animation.loop_end is not None else animation.total_frames
            lx0 = self._track_x + (ls - self._scroll_offset) * self._frame_w
            lx1 = self._track_x + (le - self._scroll_offset) * self._frame_w
            # Clamp to visible
            lx0c = max(self._track_x, min(self._track_x + self._track_w, lx0))
            lx1c = max(self._track_x, min(self._track_x + self._track_w, lx1))
            if lx1c > lx0c:
                region_rect = pygame.Rect(lx0c, track_y + 1, lx1c - lx0c, 38)
                pygame.draw.rect(surface, COLOR_LOOP_REGION, region_rect)
            # Start bracket
            if self._track_x <= lx0 <= self._track_x + self._track_w and animation.loop_start is not None:
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx0, track_y + 2), (lx0, track_y + 38), 2)
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx0, track_y + 2), (lx0 + 6, track_y + 2), 2)
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx0, track_y + 38), (lx0 + 6, track_y + 38), 2)
            # End bracket
            if self._track_x <= lx1 <= self._track_x + self._track_w and animation.loop_end is not None:
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx1, track_y + 2), (lx1, track_y + 38), 2)
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx1, track_y + 2), (lx1 - 6, track_y + 2), 2)
                pygame.draw.line(surface, COLOR_LOOP_MARKER, (lx1, track_y + 38), (lx1 - 6, track_y + 38), 2)
            # Loop count label
            if animation.has_loop_region():
                mid_x = (lx0c + lx1c) // 2
                lbl = self.font_small.render(f"x{animation.loop_count}", True, COLOR_LOOP_MARKER)
                surface.blit(lbl, (mid_x - lbl.get_width() // 2, track_y + 3))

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

        # Ghost connection U-arrows (drawn below the track)
        COLOR_GHOST = (80, 200, 200)
        COLOR_GHOST_SWAP = (240, 150, 60)   # ghost con Swap L-R
        ghost_pairs = []
        for kf in animation.keyframes:
            if kf.ghost_of is None:
                continue
            gx = self._track_x + (kf.frame_index - self._scroll_offset) * self._frame_w + self._frame_w // 2
            sx_src = self._track_x + (kf.ghost_of - self._scroll_offset) * self._frame_w + self._frame_w // 2
            if (gx < self._track_x and sx_src < self._track_x) or \
               (gx > self._track_x + self._track_w and sx_src > self._track_x + self._track_w):
                continue
            ghost_pairs.append((gx, sx_src, COLOR_GHOST_SWAP if kf.ghost_swap else COLOR_GHOST))
        # Sort by span width so narrower arrows get closer rows
        ghost_pairs.sort(key=lambda p: abs(p[1] - p[0]))
        arrow_base_y = track_y + 42  # just below the track
        arrow_row_h = 6  # vertical spacing between arrow rows
        for row_idx, (gx, sx_src, ghost_color) in enumerate(ghost_pairs):
            mid_y = arrow_base_y + 4 + row_idx * arrow_row_h
            # U-shape: down from ghost KF, horizontal, up to source KF
            pygame.draw.line(surface, ghost_color, (gx, track_y + 38), (gx, mid_y), 1)
            pygame.draw.line(surface, ghost_color, (gx, mid_y), (sx_src, mid_y), 1)
            pygame.draw.line(surface, ghost_color, (sx_src, mid_y), (sx_src, track_y + 38), 1)
            # Arrow head at source end (top of the ascending line)
            pygame.draw.polygon(surface, ghost_color,
                [(sx_src - 3, track_y + 42), (sx_src + 3, track_y + 42), (sx_src, track_y + 38)])

        # Keyframe diamonds
        for kf in animation.keyframes:
            fx = self._track_x + (kf.frame_index - self._scroll_offset) * self._frame_w + self._frame_w // 2
            if fx < self._track_x or fx > self._track_x + self._track_w:
                continue
            if kf.ghost_of is not None:
                color = COLOR_GHOST_SWAP if kf.ghost_swap else COLOR_GHOST
            elif kf.frame_index == self.current_frame:
                color = self.COLOR_KF_SELECTED
            else:
                color = self.COLOR_KEYFRAME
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

        # Compute info Y below ghost arrows
        ghost_rows = len(ghost_pairs)
        info_y = arrow_base_y + max(8, 4 + ghost_rows * arrow_row_h + 4)

        # Ghost picking hint
        if self._ghost_picking:
            hint = self.font_small.render("Clicca il KF sorgente...", True, COLOR_GHOST)
            surface.blit(hint, (self.panel_x + self.panel_w - hint.get_width() - 10, info_y))
        kf_at_current = None
        for kf in animation.keyframes:
            if kf.frame_index == self.current_frame:
                kf_at_current = kf
                break

        if kf_at_current:
            off_str = ""
            if kf_at_current.ghost_of is not None:
                ghost_info = f"  Ghost di KF @{kf_at_current.ghost_of + 1}"
                resolved = animation._resolve_kf(kf_at_current)
                if resolved is not kf_at_current:
                    off_str = ghost_info + ("  + Swap L-R" if kf_at_current.ghost_swap else "")
                else:
                    off_str = f"  Ghost di KF @{kf_at_current.ghost_of + 1} (sorgente non trovata!)"
            elif kf_at_current.offset_x != 0 or kf_at_current.offset_y != 0:
                off_str = f"  Offset: ({kf_at_current.offset_x:.1f}, {kf_at_current.offset_y:.1f})"
            lbl = self.font_small.render(f"KF @ frame {kf_at_current.frame_index + 1}{off_str}", True, (180, 180, 100))
            surface.blit(lbl, (self.panel_x + 5, info_y))
        else:
            hint = self.font_small.render("Nessun keyframe qui. [+ KF] per aggiungere.", True, (100, 100, 100))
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

        # Track click: check keyframe diamonds first (allows selecting KFs beyond total_frames)
        track_rect = pygame.Rect(self._track_x, self._track_y, self._track_w, 40)
        if track_rect.collidepoint(mx, my):
            # Check if click is near a keyframe diamond
            for kf in animation.keyframes:
                fx = self._track_x + (kf.frame_index - self._scroll_offset) * self._frame_w + self._frame_w // 2
                if abs(mx - fx) <= 8 and self._track_y + 4 <= my <= self._track_y + 28:
                    # Ghost picking mode: link current KF to clicked KF
                    if self._ghost_picking:
                        if kf.frame_index != self.current_frame and kf.ghost_of is None:
                            for cur_kf in animation.keyframes:
                                if cur_kf.frame_index == self.current_frame:
                                    cur_kf.ghost_of = kf.frame_index
                                    cur_kf.ghost_swap = False
                                    break
                        self._ghost_picking = False
                        return True
                    # Auto-extend total_frames if KF is beyond range
                    if kf.frame_index >= animation.total_frames:
                        animation.total_frames = kf.frame_index + 1
                    self.current_frame = kf.frame_index
                    self._dragging_scrubber = True
                    return True
            # General track click (cancel ghost picking if clicking empty area)
            if self._ghost_picking:
                self._ghost_picking = False
                return True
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
            if self.playing:
                self._effective_frame = self.current_frame  # sync on play start
        elif label == "+ KF":
            # Capture current bone angles as keyframe
            angles = {}
            for bone_name, bone in skeleton.bones.items():
                if bone_name != "root":
                    angles[bone_name] = bone.angle
            animation.add_keyframe(self.current_frame, angles,
                                   bone_scales=skeleton.get_scales())
        elif label == "- KF":
            animation.remove_keyframe(self.current_frame)
        elif label == "<<":
            self.current_frame = max(0, self.current_frame - 1)
        elif label == ">>":
            self.current_frame = min(animation.total_frames - 1, self.current_frame + 1)
        elif label == "Frames-":
            self._insert_remove_frame(animation, -1)
        elif label == "Frames+":
            self._insert_remove_frame(animation, +1)
        elif label == "FPS-":
            lower = [f for f in self.GAME_FPS if f < animation.fps]
            animation.fps = lower[-1] if lower else self.GAME_FPS[0]
        elif label == "FPS+":
            higher = [f for f in self.GAME_FPS if f > animation.fps]
            animation.fps = higher[0] if higher else self.GAME_FPS[-1]
        elif label == "Copia":
            # Copy keyframe at current frame
            for kf in animation.keyframes:
                if kf.frame_index == self.current_frame:
                    self._clipboard_angles = dict(kf.bone_angles)
                    self._clipboard_scales = dict(kf.bone_scales)
                    self._clipboard_offset = (kf.offset_x, kf.offset_y)
                    break
        elif label == "Incolla":
            # Paste copied keyframe at current frame
            if self._clipboard_angles is not None:
                animation.add_keyframe(self.current_frame, dict(self._clipboard_angles),
                                       self._clipboard_offset[0], self._clipboard_offset[1],
                                       self._clipboard_scales)
                # Apply pasted angles to skeleton
                for bone_name, angle in self._clipboard_angles.items():
                    if bone_name in skeleton.bones:
                        skeleton.bones[bone_name].angle = angle
        elif label == "KF<":
            # Move keyframe at current frame one position left
            self._move_keyframe(animation, self.current_frame, -1)
        elif label == "KF>":
            # Move keyframe at current frame one position right
            self._move_keyframe(animation, self.current_frame, +1)
        elif label == "All<":
            self._move_all_keyframes(animation, -1)
        elif label == "All>":
            self._move_all_keyframes(animation, +1)
        elif label in ("OX-", "OX+", "OY-", "OY+"):
            self._adjust_kf_offset(animation, label)
        elif label == "SkipLast":
            animation.skip_last_kf = not animation.skip_last_kf
        elif label == "Swap L-R":
            self._swap_left_right(animation, skeleton)
        elif label == "Arti R>L":
            half = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
            self._copy_limbs_right_to_left(animation, skeleton, half)
        elif label == "FlipH":
            self._flip_keyframe(animation, skeleton, horizontal=True)
        elif label == "FlipV":
            self._flip_keyframe(animation, skeleton, horizontal=False)
        elif label == "Ghost":
            self._handle_ghost(animation)
        elif label == "Loop[":
            self._toggle_loop_start(animation)
        elif label == "Loop]":
            self._toggle_loop_end(animation)
        elif label.startswith("Rx"):
            # Cycle loop_count: 2 -> 3 -> ... -> 8 -> 1 (off) -> 2
            if animation.loop_count >= 8:
                animation.loop_count = 1
            else:
                animation.loop_count = max(2, animation.loop_count + 1)

    def _handle_ghost(self, animation):
        """Toggle ghost mode on current keyframe, or enter picking mode."""
        kf_at_current = None
        for kf in animation.keyframes:
            if kf.frame_index == self.current_frame:
                kf_at_current = kf
                break
        if kf_at_current is None:
            return
        if kf_at_current.ghost_of is not None:
            # Already a ghost: remove ghost link
            kf_at_current.ghost_of = None
            self._ghost_picking = False
        else:
            # Enter picking mode: next KF diamond click sets ghost source
            self._ghost_picking = True

    def _swap_left_right(self, animation, skeleton):
        """Scambia le rotazioni delle ossa *_l con quelle *_r nel keyframe
        corrente. A differenza di FlipH il personaggio non cambia verso:
        serve a ricavare il secondo passo di camminata e corsa dal primo."""
        kf = next((k for k in animation.keyframes
                   if k.frame_index == self.current_frame), None)
        if kf is None:
            return
        if kf.ghost_of is not None:
            # Su un ghost fa da filtro: la posa resta legata alla sorgente
            kf.ghost_swap = not kf.ghost_swap
        else:
            kf.swap_left_right()
        # Mostra subito la nuova posa
        for bn, angle in animation._resolve_kf(kf).bone_angles.items():
            if bn in skeleton.bones:
                skeleton.bones[bn].angle = angle

    def _copy_limbs_right_to_left(self, animation, skeleton, half_cycle: bool):
        """Copia gli arti destri (*_r) sui sinistri (*_l) in tutti i keyframe,
        specchiati: per le viste di spalle o di fronte.
        Ordine invertito (l'ultimo sul primo) oppure, con half_cycle, lo
        stesso ordine spostato di mezzo ciclo. I ghost seguono la sorgente."""
        kfs = [k for k in animation.keyframes if k.ghost_of is None]
        n = len(kfs)
        # Copia prima di scrivere: ogni keyframe è sia sorgente che destinazione
        src = [(dict(k.bone_angles), dict(k.bone_scales)) for k in kfs]
        pairs = [(bn, bn[:-2] + '_l') for bn in skeleton.bones
                 if bn.endswith('_r') and bn[:-2] + '_l' in skeleton.bones]
        for i, kf in enumerate(kfs):
            angles, scales = src[(i + n // 2) % n if half_cycle else n - 1 - i]
            for right, left in pairs:
                if right in angles:
                    parent = skeleton.bones[left].parent
                    base = math.pi if parent.name == "root" else 0.0
                    kf.bone_angles[left] = base - angles[right]
                kf.bone_scales.pop(left, None)
                if right in scales:
                    kf.bone_scales[left] = scales[right]
        for right, left in pairs:
            if right in animation.bone_lengths:
                animation.bone_lengths[left] = animation.bone_lengths[right]

    def _flip_keyframe(self, animation, skeleton, horizontal: bool):
        """Flip bone angles in current keyframe.
        FlipH swaps _l/_r paired bone angles + negates all.
        FlipV negates all angles."""
        kf = None
        for k in animation.keyframes:
            if k.frame_index == self.current_frame:
                kf = k
                break
        if kf is None or not kf.bone_angles:
            return

        if horizontal:
            # Build _l/_r swap pairs
            bone_names = set(kf.bone_angles.keys())
            swap_pairs = {}
            for bn in bone_names:
                if bn.endswith('_l'):
                    partner = bn[:-2] + '_r'
                    if partner in bone_names:
                        swap_pairs[bn] = partner
                        swap_pairs[partner] = bn

            old_angles = dict(kf.bone_angles)
            new_angles = {}
            for bn, angle in old_angles.items():
                src_bn = swap_pairs.get(bn, bn)
                src_angle = old_angles.get(src_bn, angle)
                if bn in skeleton.bones and skeleton.bones[bn].parent is not None:
                    if skeleton.bones[bn].parent.name == "root":
                        new_angles[bn] = math.pi - src_angle
                    else:
                        new_angles[bn] = -src_angle
                else:
                    new_angles[bn] = -src_angle
            kf.bone_angles = new_angles
            kf.swap_scales()
            kf.offset_x = -kf.offset_x
        else:
            new_angles = {}
            for bn, angle in kf.bone_angles.items():
                new_angles[bn] = -angle
            kf.bone_angles = new_angles
            kf.offset_y = -kf.offset_y

        # Apply flipped angles to skeleton for immediate visual feedback
        for bn, angle in kf.bone_angles.items():
            if bn in skeleton.bones:
                skeleton.bones[bn].angle = angle

    def _adjust_kf_offset(self, animation, label: str):
        """Adjust offset_x/offset_y of keyframe at current frame."""
        kf = None
        for k in animation.keyframes:
            if k.frame_index == self.current_frame:
                kf = k
                break
        if kf is None:
            return
        if label == "OX-":
            kf.offset_x -= 1
        elif label == "OX+":
            kf.offset_x += 1
        elif label == "OY-":
            kf.offset_y -= 1
        elif label == "OY+":
            kf.offset_y += 1

    def _move_all_keyframes(self, animation, direction: int):
        """Shift all keyframes by direction (-1 or +1)."""
        if not animation.keyframes:
            return
        # Check bounds: no keyframe should go out of range
        if direction < 0 and animation.keyframes[0].frame_index <= 0:
            return
        if direction > 0 and animation.keyframes[-1].frame_index >= animation.total_frames - 1:
            return
        for kf in animation.keyframes:
            kf.frame_index += direction
            if kf.ghost_of is not None:
                kf.ghost_of += direction
        if animation.loop_start is not None:
            animation.loop_start = max(0, animation.loop_start + direction)
        if animation.loop_end is not None:
            animation.loop_end = min(animation.total_frames, animation.loop_end + direction)
        self.current_frame = max(0, min(animation.total_frames - 1, self.current_frame + direction))

    def _move_keyframe(self, animation, frame_index: int, direction: int):
        """Move a keyframe by direction (-1 or +1). Also moves the scrubber."""
        target = frame_index + direction
        if target < 0 or target >= animation.total_frames:
            return
        # Find keyframe at current position
        src_kf = None
        for kf in animation.keyframes:
            if kf.frame_index == frame_index:
                src_kf = kf
                break
        if src_kf is None:
            return
        # Check if target already has a keyframe
        for kf in animation.keyframes:
            if kf.frame_index == target:
                return  # blocked, don't overwrite
        old_index = src_kf.frame_index
        src_kf.frame_index = target
        # Update ghost references pointing to the moved KF
        for kf in animation.keyframes:
            if kf.ghost_of == old_index:
                kf.ghost_of = target
        animation.keyframes.sort(key=lambda k: k.frame_index)
        self.current_frame = target

    def _insert_remove_frame(self, animation, direction: int):
        """Insert (+1) or remove (-1) a frame at the cursor position.
        Keyframes after the cursor are shifted accordingly."""
        cur = self.current_frame
        if direction > 0:
            # Insert a frame: total grows, KFs after cursor shift right
            animation.total_frames += 1
            for kf in animation.keyframes:
                if kf.frame_index > cur:
                    kf.frame_index += 1
                if kf.ghost_of is not None and kf.ghost_of > cur:
                    kf.ghost_of += 1
            # Shift loop markers
            if animation.loop_start is not None and animation.loop_start > cur:
                animation.loop_start += 1
            if animation.loop_end is not None and animation.loop_end > cur:
                animation.loop_end += 1
        else:
            # Remove a frame: find the gap the cursor is in
            # Don't remove if a KF sits exactly here
            for kf in animation.keyframes:
                if kf.frame_index == cur:
                    return
            if animation.total_frames <= 1:
                return
            # Shift KFs after cursor left by 1
            for kf in animation.keyframes:
                if kf.frame_index > cur:
                    kf.frame_index -= 1
                if kf.ghost_of is not None and kf.ghost_of > cur:
                    kf.ghost_of -= 1
            # Shift loop markers
            if animation.loop_start is not None and animation.loop_start > cur:
                animation.loop_start -= 1
            if animation.loop_end is not None and animation.loop_end > cur:
                animation.loop_end -= 1
            animation.total_frames -= 1
            if self.current_frame >= animation.total_frames:
                self.current_frame = animation.total_frames - 1

    def _toggle_loop_start(self, animation):
        """Set or clear loop start at current frame."""
        if animation.loop_start == self.current_frame:
            animation.loop_start = None  # toggle off
        else:
            animation.loop_start = self.current_frame
            # Ensure start < end
            if animation.loop_end is not None and animation.loop_start >= animation.loop_end:
                animation.loop_end = None

    def _toggle_loop_end(self, animation):
        """Set or clear loop end at current frame."""
        if animation.loop_end == self.current_frame:
            animation.loop_end = None  # toggle off
        else:
            animation.loop_end = self.current_frame
            # Ensure start < end
            if animation.loop_start is not None and animation.loop_end <= animation.loop_start:
                animation.loop_start = None

    def update(self, dt: float, animation):
        """Advance playback using effective (expanded) frame counter."""
        if not self.playing or animation is None:
            return
        self.play_timer += dt
        frame_dur = 1.0 / max(1, animation.fps)
        if self.play_timer >= frame_dur:
            self.play_timer -= frame_dur
            self._effective_frame += 1
            eff_total = animation.get_effective_total_frames()
            # skip_last_kf: skip the last effective frame if base anim ends with a KF
            end_frame = eff_total
            if animation.skip_last_kf and animation.loop and animation.keyframes:
                last_kf = animation.keyframes[-1]
                if last_kf.frame_index == animation.total_frames - 1:
                    end_frame = eff_total - 1
            if self._effective_frame >= end_frame:
                if animation.loop:
                    self._effective_frame = 0
                else:
                    self._effective_frame = eff_total - 1
                    self.playing = False
            # Map effective frame to base frame for the rest of the editor
            self.current_frame = animation.map_effective_frame(self._effective_frame)

    def handle_scroll(self, direction: int, animation) -> bool:
        if animation is None:
            return False
        if direction > 0:
            self._scroll_offset = max(0, self._scroll_offset - 2)
        else:
            max_off = max(0, animation.total_frames - self._track_w // self._frame_w)
            self._scroll_offset = min(max_off, self._scroll_offset + 2)
        return True
