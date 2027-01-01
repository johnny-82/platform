"""Skeleton Animation Editor - standalone tool for bone-based sprite animation."""

import pygame
import sys
import math
import os
import shutil
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from core import VGAPalette, SpriteFormat, DrawingCanvas, SkeletonProject, SkeletonFormat, PartBinding
from editors.bone_editor import BoneEditor
from editors.part_editor import PartEditor
from editors.timeline_editor import TimelineEditor


class FilePicker:
    """Simple in-app file picker overlay."""

    COLOR_BG = (35, 35, 40)
    COLOR_ITEM = (50, 50, 55)
    COLOR_ITEM_SEL = (60, 80, 120)
    COLOR_BORDER = (100, 100, 100)

    def __init__(self):
        self.active = False
        self.title = ""
        self.directory = ""
        self.extension = ""
        self.files = []
        self.scroll = 0
        self.callback = None
        self.allow_new = False  # show "new file" text input
        self.new_name = ""
        self._item_rects = []
        self._close_rect = None
        self._new_rect = None
        self.font = pygame.font.Font(None, 22)
        self.font_small = pygame.font.Font(None, 18)
        self.font_title = pygame.font.Font(None, 26)

    def open(self, title: str, directory: str, extension: str, callback, allow_new=False):
        self.active = True
        self.title = title
        self.directory = directory
        self.extension = extension
        self.callback = callback
        self.allow_new = allow_new
        self.new_name = ""
        self.scroll = 0
        self._scan_files()

    def _scan_files(self):
        self.files = []
        d = Path(self.directory)
        if d.is_dir():
            for f in sorted(d.iterdir()):
                if f.suffix == self.extension:
                    self.files.append(f)

    def render(self, surface: pygame.Surface):
        if not self.active:
            return
        sw, sh = surface.get_size()
        # Dim background
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 140))
        surface.blit(overlay, (0, 0))

        # Panel
        pw, ph = 400, 500
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        panel = pygame.Rect(px, py, pw, ph)
        pygame.draw.rect(surface, self.COLOR_BG, panel)
        pygame.draw.rect(surface, self.COLOR_BORDER, panel, 2)

        # Title
        t = self.font_title.render(self.title, True, (220, 220, 220))
        surface.blit(t, (px + 10, py + 8))

        # Close button
        self._close_rect = pygame.Rect(px + pw - 30, py + 5, 24, 24)
        pygame.draw.rect(surface, (120, 50, 50), self._close_rect)
        pygame.draw.rect(surface, self.COLOR_BORDER, self._close_rect, 1)
        t = self.font.render("X", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._close_rect.center))

        # Directory label
        dir_lbl = self.font_small.render(str(self.directory), True, (120, 120, 120))
        surface.blit(dir_lbl, (px + 10, py + 34))

        # File list
        list_y = py + 54
        max_visible = 18
        self._item_rects = []
        for i in range(max_visible):
            idx = self.scroll + i
            if idx >= len(self.files):
                break
            f = self.files[idx]
            ry = list_y + i * 22
            rect = pygame.Rect(px + 8, ry, pw - 16, 20)
            self._item_rects.append((rect, idx))
            pygame.draw.rect(surface, self.COLOR_ITEM, rect)
            pygame.draw.rect(surface, (70, 70, 70), rect, 1)
            t = self.font_small.render(f.name, True, (200, 200, 200))
            surface.blit(t, (rect.x + 6, rect.y + 3))

        if not self.files:
            t = self.font_small.render("(nessun file trovato)", True, (100, 100, 100))
            surface.blit(t, (px + 10, list_y + 10))

        # New file input
        if self.allow_new:
            new_y = py + ph - 36
            t = self.font_small.render("Nuovo:", True, (180, 180, 180))
            surface.blit(t, (px + 10, new_y + 3))
            self._new_rect = pygame.Rect(px + 60, new_y, pw - 130, 22)
            pygame.draw.rect(surface, (50, 50, 60), self._new_rect)
            pygame.draw.rect(surface, self.COLOR_BORDER, self._new_rect, 1)
            nt = self.font_small.render(self.new_name + "_", True, (220, 220, 220))
            surface.blit(nt, (self._new_rect.x + 4, self._new_rect.y + 3))
            # OK button
            ok_rect = pygame.Rect(px + pw - 60, new_y, 50, 22)
            self._ok_rect = ok_rect
            pygame.draw.rect(surface, (60, 100, 60), ok_rect)
            pygame.draw.rect(surface, self.COLOR_BORDER, ok_rect, 1)
            t = self.font_small.render("OK", True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=ok_rect.center))
        else:
            self._new_rect = None
            self._ok_rect = None

    def handle_click(self, mx, my) -> bool:
        if not self.active:
            return False
        # Close
        if self._close_rect and self._close_rect.collidepoint(mx, my):
            self.active = False
            return True
        # File items
        for rect, idx in self._item_rects:
            if rect.collidepoint(mx, my):
                self.active = False
                if self.callback:
                    self.callback(str(self.files[idx]))
                return True
        # OK button for new file
        if self._ok_rect and self._ok_rect.collidepoint(mx, my):
            if self.new_name.strip():
                name = self.new_name.strip()
                if not name.endswith(self.extension):
                    name += self.extension
                filepath = str(Path(self.directory) / name)
                self.active = False
                if self.callback:
                    self.callback(filepath)
                return True
        return True  # consume click inside overlay

    def handle_key(self, event) -> bool:
        if not self.active:
            return False
        if event.key == pygame.K_ESCAPE:
            self.active = False
            return True
        if self.allow_new and self._new_rect:
            if event.key == pygame.K_BACKSPACE:
                self.new_name = self.new_name[:-1]
            elif event.key == pygame.K_RETURN:
                if self.new_name.strip():
                    name = self.new_name.strip()
                    if not name.endswith(self.extension):
                        name += self.extension
                    filepath = str(Path(self.directory) / name)
                    self.active = False
                    if self.callback:
                        self.callback(filepath)
            elif event.unicode and event.unicode.isprintable():
                self.new_name += event.unicode
            return True
        return True

    def handle_scroll(self, direction) -> bool:
        if not self.active:
            return False
        if direction > 0:
            self.scroll = max(0, self.scroll - 2)
        else:
            self.scroll = min(max(0, len(self.files) - 18), self.scroll + 2)
        return True


class SkeletonEditorApp:
    """Main application for the skeleton animation editor."""

    WIDTH = 1920
    HEIGHT = 1080
    BG_COLOR = (40, 40, 40)
    TITLE = "Skeleton Animation Editor"

    # Contenuto di player.spr: (animazione, numero di frame), nell'ordine
    # che il gioco si aspetta. Deve corrispondere ai PFRAME_* di src/entity.h.
    # L'animazione può chiamarsi "walk" o "walk_r": solo verso destra, la
    # sinistra la specchia il gioco.
    PLAYER_LAYOUT = [
        ("stand", 1),
        ("walk", 12),
        ("crouch", 1),
        ("interact", 1),
        ("climb", 4),
        ("run", 12),
        ("wait", None),     # None: quanti ce ne sono, solo per l'ultima
    ]
    PLAYER_MAX_FRAMES = 64  # SPR_MAX_FRAMES di src/sprite.h

    # Layout constants
    TOOLBAR_H = 30
    TOP_Y = 30
    TOP_H = 880
    BOT_Y = 915
    BOT_H = 160
    ANIM_W = 280
    ANIM_H = 540
    BONE_CANVAS_X = 290
    BONE_CANVAS_W = 620
    PART_X = 920
    PART_W = 600
    PREVIEW_X = 1530
    BONE_TREE_W = 280
    BONE_TREE_Y = 575
    BONE_TREE_H = 500
    TIMELINE_X = 290

    def __init__(self, assets_path: str = None):
        pygame.init()
        self.screen = pygame.display.set_mode((self.WIDTH, self.HEIGHT))
        pygame.display.set_caption(self.TITLE)
        self.clock = pygame.time.Clock()
        self.running = True

        self.assets_path = Path(assets_path) if assets_path else Path(__file__).parent.parent / 'assets'
        self.palette = VGAPalette()
        self._load_palette()
        self._palette_colors = None

        # Project
        self.project = SkeletonProject.create_humanoid()
        self.skel_filepath = None
        self.dirty = False

        # Current animation
        self.current_anim_idx = 0
        self.anim_scroll = 0
        self.bone_tree_scroll = 0

        # Panels
        self.bone_editor = BoneEditor(self.BONE_CANVAS_X, self.TOP_Y,
                                       self.BONE_CANVAS_W, self.TOP_H)
        self.part_editor = PartEditor(self.PART_X, self.TOP_Y,
                                       self.PART_W, self.TOP_H)
        self.timeline = TimelineEditor(self.TIMELINE_X, self.BOT_Y,
                                        self.WIDTH - self.TIMELINE_X - 5, self.BOT_H)

        # Fonts
        self.font_label = pygame.font.Font(None, 22)
        self.font_small = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # UI state
        self.mouse_dragging = False
        self.drag_target = None  # 'bone', 'part', 'timeline'
        self._anim_list_rects = []
        self._bone_tree_rects = []
        self._toolbar_btn_rects = {}
        self._bone_edit_rects = {}  # rects for bone editing controls

        # Bone editing
        self._editing_bone_name = False
        self._bone_name_text = ""

        # Animation name editing
        self._editing_anim_name = False
        self._anim_name_text = ""

        # Part bindings UI
        self.current_binding_idx = -1
        self._binding_list_rects = []
        self._binding_btn_rects = []
        self._binding_scroll = 0

        # File picker
        self.file_picker = FilePicker()

        # Quit confirmation
        self._quit_confirm = False
        self._quit_btn_rects = {}

        # Preview
        self.preview_x = self.PREVIEW_X
        self.preview_y = self.TOP_Y
        self.preview_zoom = 6

    def _load_palette(self):
        pal_file = self.assets_path / 'bg_pal.raw'
        if pal_file.exists():
            self.palette.load_raw(str(pal_file))

    def _get_palette_colors(self):
        if self._palette_colors is None:
            self._palette_colors = self.palette.to_pygame_palette()
        return self._palette_colors

    def _current_animation(self):
        if 0 <= self.current_anim_idx < len(self.project.animations):
            return self.project.animations[self.current_anim_idx]
        return None

    # -- Main loop --

    def run(self):
        try:
            while self.running:
                dt = self.clock.tick(60) / 1000.0
                self._handle_events()
                self._update(dt)
                self._render()
                pygame.display.flip()
        except Exception:
            self._emergency_save()
            raise
        pygame.quit()

    def _emergency_save(self):
        """Dopo un errore imprevisto salva il lavoro in un file a parte,
        senza toccare il progetto."""
        if not self.dirty:
            return
        base = Path(self.skel_filepath) if self.skel_filepath else self.assets_path / "senza_nome.skel"
        path = base.with_name(base.stem + "_recupero.skel")
        try:
            if SkeletonFormat.save(str(path), self.project):
                print(f"ERRORE: il lavoro non salvato è in {path}")
        except Exception as e:
            print(f"ERRORE: salvataggio di emergenza fallito: {e}")

    def _update(self, dt: float):
        anim = self._current_animation()
        self.timeline.update(dt, anim)
        self.project.skeleton.use_lengths(anim)
        # Apply current pose to skeleton (skip when user is dragging a bone)
        if anim:
            off_x, off_y = anim.get_offset_at(self.timeline.current_frame)
            self.project.current_off_x = off_x
            self.project.current_off_y = off_y
            if not (self.mouse_dragging and self.drag_target == 'bone'):
                pose = anim.get_pose_at(self.timeline.current_frame)
                for bone_name, angle in pose.items():
                    if bone_name in self.project.skeleton.bones:
                        self.project.skeleton.bones[bone_name].angle = angle
                # Reset root angle to 0 if not in pose (old keyframes without root)
                if "root" not in pose:
                    self.project.skeleton.root.angle = 0.0
                self.project.skeleton.use_scales(
                    anim.get_scales_at(self.timeline.current_frame))
                self.project.skeleton.resolve(self.project.origin_x + off_x, self.project.origin_y + off_y)
        else:
            self.project.current_off_x = 0.0
            self.project.current_off_y = 0.0

    # -- Rendering --

    def _render(self):
        self.screen.fill(self.BG_COLOR)
        pal = self._get_palette_colors()

        # Toolbar
        self._render_toolbar()

        # Animation list (left panel)
        self._render_anim_list()

        # Bone tree (bottom-left)
        self._render_bone_tree()

        # Bone canvas
        anim_flip = self._current_animation().flip_h if self._current_animation() else False
        cur = self._current_animation()
        self.bone_editor.render(self.screen, self.project, pal, anim_flip,
                                cur.part_bindings if cur else None)

        # Part editor
        self.part_editor.render(self.screen, self.project.parts,
                                self.project.skeleton.bones, pal)

        # Timeline
        self.timeline.render(self.screen, self._current_animation(),
                             self.project.skeleton)

        # Preview
        self._render_preview(pal)

        # File picker overlay (on top of everything)
        self.file_picker.render(self.screen)

        # Quit confirmation overlay
        if self._quit_confirm:
            self._render_quit_confirm()

    def _render_quit_confirm(self):
        sw, sh = self.screen.get_size()
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 140))
        self.screen.blit(overlay, (0, 0))

        pw, ph = 340, 120
        px = (sw - pw) // 2
        py = (sh - ph) // 2
        pygame.draw.rect(self.screen, (35, 35, 40), (px, py, pw, ph))
        pygame.draw.rect(self.screen, (100, 100, 100), (px, py, pw, ph), 2)

        t = self.font_label.render("Modifiche non salvate!", True, (255, 200, 100))
        self.screen.blit(t, (px + pw // 2 - t.get_width() // 2, py + 12))

        self._quit_btn_rects = {}
        btn_defs = [
            ("Salva [S]", (60, 120, 60)),
            ("Esci [N]", (120, 60, 60)),
            ("Annulla", (80, 80, 80)),
        ]
        bw = 95
        bx = px + (pw - len(btn_defs) * (bw + 8)) // 2
        by = py + 65
        for label, color in btn_defs:
            rect = pygame.Rect(bx, by, bw, 30)
            self._quit_btn_rects[label] = rect
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_btn.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx += bw + 8

    def _handle_quit_confirm_click(self, mx, my):
        for label, rect in self._quit_btn_rects.items():
            if rect.collidepoint(mx, my):
                if label.startswith("Salva"):
                    self._save()
                    self.running = False
                elif label.startswith("Esci"):
                    self.running = False
                else:
                    self._quit_confirm = False
                return
        # Click outside buttons = cancel
        self._quit_confirm = False

    def _render_toolbar(self):
        self._toolbar_btn_rects = {}
        bx = 5
        by = 3
        for label, color in [
            ("Nuovo", (60, 80, 120)),
            ("Carica", (60, 100, 60)),
            ("Salva", (60, 100, 60)),
            ("Esporta .spr", (120, 100, 60)),
            ("Esporta player.spr", (150, 90, 40)),
            ("Umanoide", (80, 80, 120)),
            ("Palette", (100, 80, 120)),
            ("Scala+", (80, 100, 80)),
            ("Scala-", (80, 100, 80)),
        ]:
            bw = max(50, self.font_btn.size(label)[0] + 14)
            rect = pygame.Rect(bx, by, bw, 24)
            self._toolbar_btn_rects[label] = rect
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx += bw + 3

        # Sprite size controls
        bx += 8
        sz_lbl = self.font_small.render(
            f"Sprite: {self.project.sprite_w}x{self.project.sprite_h}", True, (180, 180, 180))
        self.screen.blit(sz_lbl, (bx, by + 5))
        bx += sz_lbl.get_width() + 4
        for label in ["W-", "W+", "H-", "H+"]:
            rect = pygame.Rect(bx, by + 1, 28, 22)
            self._toolbar_btn_rects[f"sz_{label}"] = rect
            pygame.draw.rect(self.screen, (60, 60, 80), rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx += 31

        # Origin controls
        bx += 4
        orig_lbl = self.font_small.render(
            f"Orig: ({self.project.origin_x},{self.project.origin_y})", True, (180, 180, 180))
        self.screen.blit(orig_lbl, (bx, by + 5))
        bx += orig_lbl.get_width() + 4
        for label in ["OX-", "OX+", "OY-", "OY+"]:
            rect = pygame.Rect(bx, by + 1, 32, 22)
            self._toolbar_btn_rects[f"orig_{label}"] = rect
            pygame.draw.rect(self.screen, (60, 60, 80), rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx += 35

        # File info
        bx += 8
        fname = Path(self.skel_filepath).name if self.skel_filepath else "(nuovo)"
        dirty_mark = " *" if self.dirty else ""
        info = self.font_label.render(f"{fname}{dirty_mark}", True, (180, 180, 180))
        self.screen.blit(info, (bx, by + 4))

    def _render_anim_list(self):
        lx = 5
        ly = self.TOP_Y
        lw = self.ANIM_W
        lh = self.ANIM_H
        panel = pygame.Rect(lx, ly, lw, lh)
        pygame.draw.rect(self.screen, (30, 30, 35), panel)
        pygame.draw.rect(self.screen, (80, 80, 80), panel, 1)

        title = self.font_label.render("Animazioni", True, (200, 200, 200))
        self.screen.blit(title, (lx + 5, ly + 3))

        self._anim_list_rects = []
        max_vis = 12
        for i in range(max_vis):
            idx = self.anim_scroll + i
            if idx >= len(self.project.animations):
                break
            anim = self.project.animations[idx]
            ry = ly + 24 + i * 22
            rect = pygame.Rect(lx + 3, ry, lw - 6, 20)
            self._anim_list_rects.append((rect, idx))
            bg = (60, 80, 120) if idx == self.current_anim_idx else (45, 45, 50)
            pygame.draw.rect(self.screen, bg, rect)
            # Show indicators
            marks = ""
            if anim.part_bindings is not None:
                marks += f" [{len(anim.part_bindings)}b]"
            if anim.flip_h:
                marks += " [H]"
            lbl = f"{anim.name} ({anim.total_frames}f){marks}"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            self.screen.blit(t, (rect.x + 4, rect.y + 3),
                             area=pygame.Rect(0, 0, rect.w - 8, rect.h))

        # Buttons
        btn_y = ly + 24 + max_vis * 22 + 4
        self._anim_btns = []
        for i, (label, color, bw) in enumerate([
            ("+", (60, 120, 60), 28), ("-", (120, 60, 60), 28),
            ("Dup", (60, 80, 120), 35), ("Mirror", (120, 90, 60), 50),
        ]):
            bx = lx + 3 + sum(e[2] + 3 for e in [
                ("+", None, 28), ("-", None, 28), ("Dup", None, 35), ("Mirror", None, 50)
            ][:i])
            rect = pygame.Rect(bx, btn_y, bw, 20)
            self._anim_btns.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))

        # Row 2: Rename, move up/down
        btn_y2 = btn_y + 23
        btn_defs2 = [
            ("Ren", (80, 80, 100), 32), ("^", (70, 70, 80), 22), ("v", (70, 70, 80), 22),
        ]
        bx2 = lx + 3
        for label, color, bw in btn_defs2:
            rect = pygame.Rect(bx2, btn_y2, bw, 20)
            self._anim_btns.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx2 += bw + 3

        # Anim name editing field (shown when editing)
        if self._editing_anim_name:
            name_rect = pygame.Rect(bx2 + 2, btn_y2, lw - bx2 + lx - 5, 20)
            pygame.draw.rect(self.screen, (60, 60, 80), name_rect)
            pygame.draw.rect(self.screen, (100, 100, 100), name_rect, 1)
            t = self.font_small.render(self._anim_name_text + "_", True, (220, 220, 220))
            self.screen.blit(t, (name_rect.x + 3, name_rect.y + 3))

        # --- Part Bindings section ---
        self._bindings_panel_y = btn_y2 + 26
        self._render_bindings(lx, self._bindings_panel_y, lw, ly + lh - (btn_y2 + 26))

    def _render_bindings(self, bx, by, bw, bh):
        """Render part bindings sub-section within the animation panel."""
        self._binding_list_rects = []
        self._binding_btn_rects = []

        pygame.draw.line(self.screen, (60, 60, 60), (bx + 5, by), (bx + bw - 5, by), 1)
        by += 4

        anim = self._current_animation()

        title = self.font_small.render("Parti (binding)", True, (180, 180, 180))
        self.screen.blit(title, (bx + 5, by))

        # Buttons row: Attiva/Reset, +Parte, -, Bone, FlipH
        btn_y = by
        btn_x = bx + 100
        if anim and anim.part_bindings is None:
            # Not active - show "Attiva" button
            rect = pygame.Rect(btn_x, btn_y, 50, 16)
            self._binding_btn_rects.append((rect, "Attiva"))
            pygame.draw.rect(self.screen, (60, 100, 60), rect)
            pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
            t = self.font_small.render("Attiva", True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))

            by += 18
            hint = self.font_small.render("Default: tutte le parti", True, (80, 80, 80))
            self.screen.blit(hint, (bx + 5, by + 2))
            return

        if not anim:
            return

        # Active bindings - show buttons
        btn_defs = [
            ("+", (60, 120, 60), 20),
            ("-", (120, 60, 60), 20),
            ("Bone", (80, 80, 120), 38),
            ("Flip", (100, 80, 60), 32),
            ("Reset", (90, 60, 60), 40),
        ]
        for label, color, w in btn_defs:
            rect = pygame.Rect(btn_x, btn_y, w, 16)
            self._binding_btn_rects.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            btn_x += w + 2

        by += 20

        # Binding list
        bindings = anim.part_bindings
        max_vis = max(1, (bh - 44) // 16)
        for i in range(max_vis):
            idx = self._binding_scroll + i
            if idx >= len(bindings):
                break
            b = bindings[idx]
            ry = by + i * 16
            rect = pygame.Rect(bx + 3, ry, bw - 6, 14)
            self._binding_list_rects.append((rect, idx))
            is_sel = idx == self.current_binding_idx
            bg = (60, 80, 120) if is_sel else (40, 40, 45)
            pygame.draw.rect(self.screen, bg, rect)
            flip_mark = " [H]" if b.flip_h else ""
            lbl = f"{b.part_name} -> {b.bone_name}{flip_mark}"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            self.screen.blit(t, (rect.x + 3, rect.y + 0),
                             area=pygame.Rect(0, 0, rect.w - 6, rect.h))

        if len(bindings) == 0:
            hint = self.font_small.render("Nessun binding (+)", True, (80, 80, 80))
            self.screen.blit(hint, (bx + 5, by + 2))

    def _render_bone_tree(self):
        tx = 5
        ty = self.BONE_TREE_Y
        tw = self.BONE_TREE_W
        th = self.BONE_TREE_H
        panel = pygame.Rect(tx, ty, tw, th)
        pygame.draw.rect(self.screen, (30, 30, 35), panel)
        pygame.draw.rect(self.screen, (80, 80, 80), panel, 1)

        title = self.font_label.render("Ossa", True, (200, 200, 200))
        self.screen.blit(title, (tx + 5, ty + 3))

        # Split panel: bone list (top ~300px) | edit section (bottom)
        list_h = 300
        self._bone_tree_rects = []
        ordered = self.project.skeleton.get_ordered_bones()
        max_visible = (list_h - 28) // 16
        for i in range(max_visible):
            idx = self.bone_tree_scroll + i
            if idx >= len(ordered):
                break
            bone = ordered[idx]
            depth = self.project.skeleton.get_depth(bone)
            ry = ty + 24 + i * 16
            rect = pygame.Rect(tx + 3, ry, tw - 6, 14)
            self._bone_tree_rects.append((rect, bone.name))
            is_sel = bone.name == self.bone_editor.selected_bone
            bg = (60, 80, 120) if is_sel else (40, 40, 45)
            pygame.draw.rect(self.screen, bg, rect)
            indent = "  " * min(depth, 4)
            deg = math.degrees(bone.angle)
            cur_anim = self._current_animation()
            own = "*" if cur_anim and bone.name in cur_anim.bone_lengths else ""
            lbl = f"{indent}{bone.name} ({deg:.0f}\u00b0 L:{bone.length:.1f}{own})"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            surface_rect = t.get_rect()
            # Clip text to fit
            self.screen.blit(t, (rect.x + 2, rect.y + 0),
                             area=pygame.Rect(0, 0, rect.w - 4, rect.h))

        # Scroll indicator
        if len(ordered) > max_visible:
            ind = self.font_small.render(
                f"{self.bone_tree_scroll + 1}-{min(self.bone_tree_scroll + max_visible, len(ordered))}/{len(ordered)}",
                True, (100, 100, 100))
            self.screen.blit(ind, (tx + tw - ind.get_width() - 5, ty + 3))

        # Add/remove bone buttons
        btn_y = ty + list_h
        self._bone_btns = []
        for i, (label, color) in enumerate([
            ("+Bone", (60, 120, 60)), ("-Bone", (120, 60, 60)),
        ]):
            rect = pygame.Rect(tx + 3 + i * 55, btn_y, 52, 18)
            self._bone_btns.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))

        # --- Bone edit section ---
        edit_y = btn_y + 24
        self._bone_edit_rects = {}
        sel_name = self.bone_editor.selected_bone
        if sel_name and sel_name in self.project.skeleton.bones:
            bone = self.project.skeleton.bones[sel_name]

            pygame.draw.line(self.screen, (60, 60, 60), (tx + 5, edit_y - 4), (tx + tw - 5, edit_y - 4), 1)

            # Row 1: Name (editable)
            lbl = self.font_small.render("Nome:", True, (150, 150, 150))
            self.screen.blit(lbl, (tx + 5, edit_y + 2))
            name_rect = pygame.Rect(tx + 50, edit_y, tw - 55, 18)
            self._bone_edit_rects['name'] = name_rect
            name_bg = (60, 60, 80) if self._editing_bone_name else (45, 45, 50)
            pygame.draw.rect(self.screen, name_bg, name_rect)
            pygame.draw.rect(self.screen, (100, 100, 100), name_rect, 1)
            display_name = self._bone_name_text + "_" if self._editing_bone_name else bone.name
            t = self.font_small.render(display_name, True, (220, 220, 220))
            self.screen.blit(t, (name_rect.x + 3, name_rect.y + 2))

            is_root = (sel_name == "root")

            # Row 2: Parent (or info for root)
            edit_y += 22
            if is_root:
                lbl = self.font_small.render("(origine scheletro)", True, (130, 130, 130))
            else:
                parent_name = bone.parent.name if bone.parent else "(nessuno)"
                lbl = self.font_small.render(f"Parent: {parent_name}", True, (130, 130, 130))
            self.screen.blit(lbl, (tx + 5, edit_y + 2))

            if is_root:
                # Root: show per-keyframe Offset X/Y controls
                cur_kf = self._get_current_keyframe()
                off_x = cur_kf.offset_x if cur_kf else 0.0
                off_y = cur_kf.offset_y if cur_kf else 0.0
                no_kf = cur_kf is None

                edit_y += 20
                color = (100, 100, 100) if no_kf else (200, 200, 200)
                lbl = self.font_small.render(
                    f"Offset X: {off_x:.1f}", True, color)
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                if not no_kf:
                    for i, (key, sym) in enumerate([("ox-", "-"), ("ox+", "+")]):
                        rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (60, 60, 80), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (255, 255, 255))
                        self.screen.blit(t, t.get_rect(center=rect.center))
                    for i, (key, sym) in enumerate([("ox--", "--"), ("ox++", "++")]):
                        rect = pygame.Rect(tx + 175 + i * 28, edit_y, 26, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (50, 50, 70), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (200, 200, 200))
                        self.screen.blit(t, t.get_rect(center=rect.center))

                edit_y += 22
                lbl = self.font_small.render(
                    f"Offset Y: {off_y:.1f}", True, color)
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                if not no_kf:
                    for i, (key, sym) in enumerate([("oy-", "-"), ("oy+", "+")]):
                        rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (60, 60, 80), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (255, 255, 255))
                        self.screen.blit(t, t.get_rect(center=rect.center))
                    for i, (key, sym) in enumerate([("oy--", "--"), ("oy++", "++")]):
                        rect = pygame.Rect(tx + 175 + i * 28, edit_y, 26, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (50, 50, 70), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (200, 200, 200))
                        self.screen.blit(t, t.get_rect(center=rect.center))

                if no_kf:
                    hint = self.font_small.render("(nessun kf, premi K)", True, (120, 100, 80))
                    self.screen.blit(hint, (tx + 5, edit_y + 20))

                # Angle (rotate whole skeleton — per-keyframe)
                edit_y += 22
                deg = math.degrees(bone.angle)
                color = (100, 100, 100) if no_kf else (200, 200, 200)
                lbl = self.font_small.render(f"Angolo: {deg:.1f}\u00b0", True, color)
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                if not no_kf:
                    for i, (key, sym) in enumerate([("ang-", "-"), ("ang+", "+")]):
                        rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (60, 60, 80), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (255, 255, 255))
                        self.screen.blit(t, t.get_rect(center=rect.center))
                    for i, (key, sym) in enumerate([("ang--", "--"), ("ang++", "++")]):
                        rect = pygame.Rect(tx + 175 + i * 28, edit_y, 26, 18)
                        self._bone_edit_rects[key] = rect
                        pygame.draw.rect(self.screen, (50, 50, 70), rect)
                        pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                        t = self.font_small.render(sym, True, (200, 200, 200))
                        self.screen.blit(t, t.get_rect(center=rect.center))
            else:
                # Normal bone: Length, Angle, Order
                # Row 3: Length with +/-
                edit_y += 20
                lbl = self.font_small.render(f"Lungh: {bone.length:.1f}", True, (200, 200, 200))
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                for i, (key, sym) in enumerate([("len-", "-"), ("len+", "+")]):
                    rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                    self._bone_edit_rects[key] = rect
                    pygame.draw.rect(self.screen, (60, 60, 80), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    t = self.font_small.render(sym, True, (255, 255, 255))
                    self.screen.blit(t, t.get_rect(center=rect.center))

                # Fine adjust
                for i, (key, sym) in enumerate([("len--", "--"), ("len++", "++")]):
                    rect = pygame.Rect(tx + 175 + i * 28, edit_y, 26, 18)
                    self._bone_edit_rects[key] = rect
                    pygame.draw.rect(self.screen, (50, 50, 70), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    t = self.font_small.render(sym, True, (200, 200, 200))
                    self.screen.blit(t, t.get_rect(center=rect.center))

                # Row 4: Angle with +/-
                edit_y += 22
                deg = math.degrees(bone.angle)
                lbl = self.font_small.render(f"Angolo: {deg:.1f}\u00b0", True, (200, 200, 200))
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                for i, (key, sym) in enumerate([("ang-", "-"), ("ang+", "+")]):
                    rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                    self._bone_edit_rects[key] = rect
                    pygame.draw.rect(self.screen, (60, 60, 80), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    t = self.font_small.render(sym, True, (255, 255, 255))
                    self.screen.blit(t, t.get_rect(center=rect.center))
                for i, (key, sym) in enumerate([("ang--", "--"), ("ang++", "++")]):
                    rect = pygame.Rect(tx + 175 + i * 28, edit_y, 26, 18)
                    self._bone_edit_rects[key] = rect
                    pygame.draw.rect(self.screen, (50, 50, 70), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    t = self.font_small.render(sym, True, (200, 200, 200))
                    self.screen.blit(t, t.get_rect(center=rect.center))

                # Row 5: Draw order with +/-
                edit_y += 22
                lbl = self.font_small.render(f"Ordine: {bone.order}", True, (200, 200, 200))
                self.screen.blit(lbl, (tx + 5, edit_y + 2))
                for i, (key, sym) in enumerate([("ord-", "-"), ("ord+", "+")]):
                    rect = pygame.Rect(tx + 120 + i * 24, edit_y, 22, 18)
                    self._bone_edit_rects[key] = rect
                    pygame.draw.rect(self.screen, (60, 60, 80), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    t = self.font_small.render(sym, True, (255, 255, 255))
                    self.screen.blit(t, t.get_rect(center=rect.center))

                # Row 6: la lunghezza vale per tutte le animazioni o solo per questa
                anim = self._current_animation()
                if anim:
                    edit_y += 22
                    own = sel_name in anim.bone_lengths
                    rect = pygame.Rect(tx + 5, edit_y, tw - 10, 18)
                    self._bone_edit_rects['own_len'] = rect
                    pygame.draw.rect(self.screen, (120, 90, 60) if own else (60, 60, 80), rect)
                    pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                    text = f"Lunghezza: solo in {anim.name}" if own else "Lunghezza: tutte le animazioni"
                    t = self.font_small.render(text, True, (255, 255, 255))
                    self.screen.blit(t, t.get_rect(center=rect.center),
                                     area=pygame.Rect(0, 0, rect.w - 6, rect.h))

                    # Row 7: scorcio, solo nel keyframe corrente
                    edit_y += 22
                    kf = self._get_current_keyframe()
                    can_edit = kf is not None and kf.ghost_of is None
                    lbl = self.font_small.render(
                        f"Scorcio: {bone.scale * 100:.0f}%", True,
                        (200, 200, 200) if can_edit else (100, 100, 100))
                    self.screen.blit(lbl, (tx + 5, edit_y + 2))
                    if can_edit:
                        for key, sym, x, w in [("sc-", "-", 120, 22), ("sc+", "+", 144, 22),
                                               ("sc--", "--", 175, 26), ("sc++", "++", 203, 26)]:
                            rect = pygame.Rect(tx + x, edit_y, w, 18)
                            self._bone_edit_rects[key] = rect
                            pygame.draw.rect(self.screen, (60, 60, 80), rect)
                            pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)
                            t = self.font_small.render(sym, True, (255, 255, 255))
                            self.screen.blit(t, t.get_rect(center=rect.center))
                    else:
                        hint = self.font_small.render(
                            "(ghost)" if kf else "(serve un keyframe)", True, (120, 100, 80))
                        self.screen.blit(hint, (tx + 120, edit_y + 2))

        else:
            hint = self.font_small.render("Seleziona un osso per editarlo", True, (80, 80, 80))
            self.screen.blit(hint, (tx + 5, edit_y + 5))

    def _render_preview(self, palette_colors: list):
        """Render composited sprite preview."""
        px = self.preview_x
        py = self.preview_y
        title = self.font_label.render("Anteprima", True, (200, 200, 200))
        self.screen.blit(title, (px, py))

        # Use current bone state (already set by _update or drag)
        anim = self._current_animation()
        bindings = anim.part_bindings if anim else None
        anim_flip = anim.flip_h if anim else False
        frame_data = self.project.render_current_pose(palette_colors, bindings, anim_flip)

        preview_w = self.project.sprite_w * self.preview_zoom
        preview_h = self.project.sprite_h * self.preview_zoom
        preview_rect = pygame.Rect(px, py + 20, preview_w, preview_h)
        pygame.draw.rect(self.screen, (20, 20, 25), preview_rect)

        if frame_data is not None and palette_colors:
            h, w = frame_data.shape
            canvas = DrawingCanvas(w, h, zoom=1)
            canvas.load_data(frame_data)
            cs = canvas.render(palette_colors)
            if cs:
                scaled = pygame.transform.scale(cs, (preview_w, preview_h))
                self.screen.blit(scaled, preview_rect)

        pygame.draw.rect(self.screen, (80, 80, 80), preview_rect, 1)

        # Preview at 1x too
        small_y = py + 20 + preview_h + 10
        self.screen.blit(self.font_small.render("1x:", True, (150, 150, 150)), (px, small_y))
        if frame_data is not None and palette_colors:
            h, w = frame_data.shape
            canvas1 = DrawingCanvas(w, h, zoom=1)
            canvas1.load_data(frame_data)
            cs1 = canvas1.render(palette_colors)
            if cs1:
                small_rect = pygame.Rect(px + 25, small_y, w, h)
                self.screen.blit(cs1, small_rect)
                # 2x
                scaled2 = pygame.transform.scale(cs1, (w * 2, h * 2))
                self.screen.blit(scaled2, (px + 25 + w + 10, small_y))
                # 3x
                scaled3 = pygame.transform.scale(cs1, (w * 3, h * 3))
                self.screen.blit(scaled3, (px + 25 + w + 10 + w * 2 + 10, small_y))

    # -- Event handling --

    def _try_quit(self):
        """Attempt to quit; show confirmation if dirty."""
        if self.dirty:
            self._quit_confirm = True
        else:
            self.running = False

    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._try_quit()
                return

            # Quit confirmation overlay intercepts events
            if self._quit_confirm:
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self._handle_quit_confirm_click(event.pos[0], event.pos[1])
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self._quit_confirm = False
                    elif event.key == pygame.K_s:
                        self._save()
                        self.running = False
                    elif event.key == pygame.K_n:
                        self.running = False
                continue

            # File picker intercepts all events when active
            if self.file_picker.active:
                if event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        self.file_picker.handle_click(event.pos[0], event.pos[1])
                    elif event.button in (4, 5):
                        self.file_picker.handle_scroll(1 if event.button == 4 else -1)
                elif event.type == pygame.KEYDOWN:
                    self.file_picker.handle_key(event)
                continue

            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self._handle_left_click(event.pos[0], event.pos[1])
                elif event.button == 3:
                    self._handle_right_click(event.pos[0], event.pos[1])
                elif event.button in (4, 5):
                    direction = 1 if event.button == 4 else -1
                    self._handle_scroll(direction, event.pos[0], event.pos[1])

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    self._handle_left_up()

            elif event.type == pygame.MOUSEMOTION:
                if self.mouse_dragging:
                    self._handle_drag(event.pos[0], event.pos[1])

            elif event.type == pygame.KEYDOWN:
                self._handle_key(event)

    def _handle_left_click(self, mx, my):
        # Toolbar
        for label, rect in self._toolbar_btn_rects.items():
            if rect.collidepoint(mx, my):
                self._handle_toolbar(label)
                return

        # Animation list
        for rect, idx in self._anim_list_rects:
            if rect.collidepoint(mx, my):
                self.current_anim_idx = idx
                self.timeline.current_frame = 0
                self._binding_scroll = 0
                self.current_binding_idx = -1
                return
        for rect, label in getattr(self, '_anim_btns', []):
            if rect.collidepoint(mx, my):
                self._handle_anim_button(label)
                return

        # Part bindings
        for rect, idx in self._binding_list_rects:
            if rect.collidepoint(mx, my):
                self.current_binding_idx = idx
                return
        for rect, label in self._binding_btn_rects:
            if rect.collidepoint(mx, my):
                self._handle_binding_button(label)
                return

        # Bone tree
        for rect, bone_name in self._bone_tree_rects:
            if rect.collidepoint(mx, my):
                self._commit_bone_name()
                self.bone_editor.selected_bone = bone_name
                self._editing_bone_name = False
                return
        for rect, label in getattr(self, '_bone_btns', []):
            if rect.collidepoint(mx, my):
                self._handle_bone_button(label)
                return

        # Bone edit controls
        if self._bone_edit_rects:
            for key, rect in self._bone_edit_rects.items():
                if rect.collidepoint(mx, my):
                    self._handle_bone_edit(key)
                    return

        # Bone editor
        mods = pygame.key.get_mods()
        if self.bone_editor.handle_click(mx, my, self.project, mods):
            self.mouse_dragging = True
            self.drag_target = 'bone'
            self.dirty = True
            return

        # Part editor
        before = [(p, p.name) for p in self.project.parts]
        if self.part_editor.handle_click(mx, my, self.project.parts,
                                          self.project.skeleton.bones):
            self._sync_bindings(before)
            self.mouse_dragging = True
            self.drag_target = 'part'
            self.dirty = True
            return

        # Timeline
        anim = self._current_animation()
        if self.timeline.handle_click(mx, my, anim, self.project.skeleton):
            self.mouse_dragging = True
            self.drag_target = 'timeline'
            self.dirty = True
            return

    def _sync_bindings(self, before):
        """Aggiorna i binding delle animazioni dopo una modifica alle parti.
        before: [(parte, nome)] prima della modifica.
        Parte rinominata: i binding la seguono. Parte nuova: va solo
        nell'animazione corrente; le altre che usavano "tutte le parti"
        restano con quelle che avevano."""
        for part, old_name in before:
            if part.name != old_name:
                for anim in self.project.animations:
                    for b in anim.part_bindings or []:
                        if b.part_name == old_name:
                            b.part_name = part.name

        known = {id(p) for p, _ in before}
        added = [p for p in self.project.parts if id(p) not in known]
        if not added:
            return
        current = self._current_animation()
        for anim in self.project.animations:
            if anim is current:
                if anim.part_bindings is not None:
                    anim.part_bindings += [PartBinding(p.name, p.bone_name, False)
                                           for p in added]
            elif anim.part_bindings is None:
                anim.part_bindings = [PartBinding(p.name, p.bone_name, False)
                                      for p, _ in before]

    def _handle_right_click(self, mx, my):
        mods = pygame.key.get_mods()
        if self.part_editor.handle_right_click(mx, my, self.project.parts, mods):
            self.dirty = True

    def _handle_left_up(self):
        if self.drag_target == 'bone':
            self.bone_editor.handle_drag_end()
            # Update keyframe at current frame with new bone angles
            self._update_keyframe_from_bones()
        elif self.drag_target == 'part':
            self.part_editor.handle_drag_end(self.project.parts)
        elif self.drag_target == 'timeline':
            self.timeline.handle_drag_end()
        self.mouse_dragging = False
        self.drag_target = None

    def _get_current_keyframe(self):
        """Return the keyframe at current frame, or None."""
        anim = self._current_animation()
        if not anim:
            return None
        frame = self.timeline.current_frame
        for kf in anim.keyframes:
            if kf.frame_index == frame:
                return kf
        return None

    def _update_keyframe_from_bones(self):
        """After bone drag, write current bone angles back to keyframe if one exists."""
        anim = self._current_animation()
        if not anim:
            return
        frame = self.timeline.current_frame
        for kf in anim.keyframes:
            if kf.frame_index == frame:
                if kf.ghost_of is not None:
                    return  # don't write to ghost KFs
                # Update existing keyframe with current bone angles
                for bn, bone in self.project.skeleton.bones.items():
                    kf.bone_angles[bn] = bone.angle
                kf.bone_scales = self.project.skeleton.get_scales()
                self.dirty = True
                return

    def _handle_drag(self, mx, my):
        if self.drag_target == 'bone':
            self.bone_editor.handle_drag(mx, my, self.project)
            self.dirty = True
        elif self.drag_target == 'part':
            self.part_editor.handle_drag(mx, my, self.project.parts)
            self.dirty = True
        elif self.drag_target == 'timeline':
            self.timeline.handle_drag(mx, my, self._current_animation())

    def _handle_scroll(self, direction, mx, my):
        # Bone editor zoom
        if self.bone_editor.handle_scroll(direction, mx, my):
            return
        # Timeline
        anim = self._current_animation()
        if pygame.Rect(self.timeline.panel_x, self.timeline.panel_y,
                        self.timeline.panel_w, self.timeline.panel_h).collidepoint(mx, my):
            self.timeline.handle_scroll(direction, anim)
            return
        # Part editor
        if pygame.Rect(self.part_editor.panel_x, self.part_editor.panel_y,
                        self.part_editor.panel_w, self.part_editor.panel_h).collidepoint(mx, my):
            self.part_editor.handle_scroll(direction, self.project.parts)
            return
        # Bone tree scroll
        if pygame.Rect(5, self.BONE_TREE_Y, self.BONE_TREE_W, self.BONE_TREE_H).collidepoint(mx, my):
            ordered = self.project.skeleton.get_ordered_bones()
            max_visible = (300 - 28) // 16
            max_scroll = max(0, len(ordered) - max_visible)
            if direction > 0:
                self.bone_tree_scroll = max(0, self.bone_tree_scroll - 2)
            else:
                self.bone_tree_scroll = min(max_scroll, self.bone_tree_scroll + 2)
            return
        # Anim panel area
        if mx < self.ANIM_W + 10 and my < self.BONE_TREE_Y:
            # Bindings sub-panel scroll
            bindings_y = getattr(self, '_bindings_panel_y', self.BONE_TREE_Y)
            if my >= bindings_y:
                anim = self._current_animation()
                if anim and anim.part_bindings is not None:
                    n = len(anim.part_bindings)
                    max_vis = max(1, (self.TOP_Y + self.ANIM_H - bindings_y - 44) // 16)
                    max_scroll = max(0, n - max_vis)
                    if direction > 0:
                        self._binding_scroll = max(0, self._binding_scroll - 1)
                    else:
                        self._binding_scroll = min(max_scroll, self._binding_scroll + 1)
                return
            # Anim list scroll
            max_vis = 12
            max_scroll = max(0, len(self.project.animations) - max_vis)
            if direction > 0:
                self.anim_scroll = max(0, self.anim_scroll - 1)
            else:
                self.anim_scroll = min(max_scroll, self.anim_scroll + 1)

    def _handle_key(self, event):
        mods = pygame.key.get_mods()

        # Bone name editing intercepts keys
        if self._editing_bone_name:
            if event.key == pygame.K_RETURN:
                self._commit_bone_name()
            elif event.key == pygame.K_ESCAPE:
                self._editing_bone_name = False
                self._bone_name_text = ""
            elif event.key == pygame.K_BACKSPACE:
                self._bone_name_text = self._bone_name_text[:-1]
            elif event.unicode and event.unicode.isprintable():
                self._bone_name_text += event.unicode
            return

        # Animation name editing intercepts keys
        if self._editing_anim_name:
            if event.key == pygame.K_RETURN:
                self._commit_anim_name()
            elif event.key == pygame.K_ESCAPE:
                self._editing_anim_name = False
                self._anim_name_text = ""
            elif event.key == pygame.K_BACKSPACE:
                self._anim_name_text = self._anim_name_text[:-1]
            elif event.unicode and event.unicode.isprintable():
                self._anim_name_text += event.unicode
            return

        # Part name editing intercepts keys
        if self.part_editor._editing_name:
            if event.key == pygame.K_RETURN:
                before = [(p, p.name) for p in self.project.parts]
                self.part_editor._commit_name(self.project.parts)
                self._sync_bindings(before)
                self.dirty = True
                return
            if self.part_editor.handle_key(event):
                return
        elif self.part_editor.handle_key(event):
            return

        if event.key == pygame.K_ESCAPE:
            self._try_quit()
            return

        if mods & pygame.KMOD_CTRL:
            if event.key == pygame.K_s:
                self._save()
            elif event.key == pygame.K_o:
                self._load()
            return

        if event.key == pygame.K_SPACE:
            self.timeline.playing = not self.timeline.playing
            self.timeline.play_timer = 0.0
        elif event.key == pygame.K_LEFT:
            self.timeline.current_frame = max(0, self.timeline.current_frame - 1)
        elif event.key == pygame.K_RIGHT:
            anim = self._current_animation()
            if anim:
                self.timeline.current_frame = min(anim.total_frames - 1,
                                                   self.timeline.current_frame + 1)
        elif event.key == pygame.K_k:
            # Add keyframe
            anim = self._current_animation()
            if anim:
                angles = {}
                for bn, bone in self.project.skeleton.bones.items():
                    angles[bn] = bone.angle
                anim.add_keyframe(self.timeline.current_frame, angles,
                                  bone_scales=self.project.skeleton.get_scales())
                self.dirty = True

    # -- Toolbar actions --

    def _handle_toolbar(self, label):
        if label == "Nuovo":
            self.project = SkeletonProject()
            self.skel_filepath = None
            self.dirty = False
        elif label == "Carica":
            self._load()
        elif label == "Salva":
            self._save()
        elif label == "Esporta .spr":
            self._export_spr()
        elif label == "Esporta player.spr":
            self._export_player()
        elif label == "Umanoide":
            self.project = SkeletonProject.create_humanoid()
            self.current_anim_idx = 0
            self.dirty = True
        elif label == "Palette":
            self._pick_palette()
        elif label == "Scala+":
            self._scale_skeleton(1.2)
        elif label == "Scala-":
            self._scale_skeleton(1.0 / 1.2)
        # Sprite size
        elif label == "sz_W-":
            self.project.sprite_w = max(8, self.project.sprite_w - 8)
            self.dirty = True
        elif label == "sz_W+":
            self.project.sprite_w += 8
            self.dirty = True
        elif label == "sz_H-":
            self.project.sprite_h = max(8, self.project.sprite_h - 8)
            self.dirty = True
        elif label == "sz_H+":
            self.project.sprite_h += 8
            self.dirty = True
        # Origin
        elif label == "orig_OX-":
            self.project.origin_x = max(0, self.project.origin_x - 1)
            self.dirty = True
        elif label == "orig_OX+":
            self.project.origin_x += 1
            self.dirty = True
        elif label == "orig_OY-":
            self.project.origin_y = max(0, self.project.origin_y - 1)
            self.dirty = True
        elif label == "orig_OY+":
            self.project.origin_y += 1
            self.dirty = True

    def _scale_skeleton(self, factor: float):
        """Scale all bone lengths by factor."""
        for bone_name, bone in self.project.skeleton.bones.items():
            if bone_name != "root":
                bone.base_length = max(1, bone.base_length * factor)
        for anim in self.project.animations:
            for name in anim.bone_lengths:
                anim.bone_lengths[name] = max(1, anim.bone_lengths[name] * factor)
        self.project.skeleton.resolve(self.project.origin_x + self.project.current_off_x,
                                       self.project.origin_y + self.project.current_off_y)
        self.dirty = True

    def _pick_palette(self):
        """Open file picker for .raw palette files."""
        def on_pick(filepath):
            self.palette.load_raw(filepath)
            self._palette_colors = None
            print(f"Palette importata: {filepath}")
        search_dir = str(self.assets_path)
        self.file_picker.open("Importa Palette", search_dir, ".raw", on_pick)

    def _save(self):
        if self.skel_filepath:
            # Save directly to known path
            if SkeletonFormat.save(self.skel_filepath, self.project):
                self.dirty = False
                print(f"Salvato: {self.skel_filepath}")
        else:
            # Open file picker with new file input
            def on_pick(filepath):
                self.skel_filepath = filepath
                if SkeletonFormat.save(self.skel_filepath, self.project):
                    self.dirty = False
                    print(f"Salvato: {self.skel_filepath}")
            self.file_picker.open("Salva Scheletro", str(self.assets_path), ".skel",
                                  on_pick, allow_new=True)

    def _load(self):
        def on_pick(filepath):
            proj = SkeletonFormat.load(filepath)
            if proj:
                self.project = proj
                self.skel_filepath = filepath
                self.current_anim_idx = 0
                self.dirty = False
                self._palette_colors = None
                print(f"Caricato: {filepath}")
        self.file_picker.open("Carica Scheletro", str(self.assets_path), ".skel", on_pick)

    def _export_spr(self):
        anim = self._current_animation()
        if not anim:
            print("Nessuna animazione da esportare")
            return
        frames = self._animation_frames(self.current_anim_idx)
        out_path = str(self.assets_path / f"{anim.name}.spr")
        if SpriteFormat.save(out_path, frames, anim.fps):
            print(f"Esportato: {out_path} ({len(frames)} frames)")
        else:
            print(f"Errore esportazione: {out_path}")

    def _animation_frames(self, anim_idx):
        """Disegna tutti i frame da esportare di un'animazione."""
        anim = self.project.animations[anim_idx]
        frames = []
        # Save current bone state
        saved_angles = {bn: b.angle for bn, b in self.project.skeleton.bones.items()}
        saved_scales = self.project.skeleton.get_scales()
        eff_total = anim.get_effective_total_frames()
        export_count = eff_total
        if anim.skip_last_kf and anim.loop and anim.keyframes:
            if anim.keyframes[-1].frame_index == anim.total_frames - 1:
                export_count = eff_total - 1
        for ef in range(export_count):
            base_f = anim.map_effective_frame(ef)
            frame_data = self.project.render_frame(anim_idx, base_f)
            frames.append(frame_data)
        # Restore
        for bn, a in saved_angles.items():
            if bn in self.project.skeleton.bones:
                self.project.skeleton.bones[bn].angle = a
        self.project.skeleton.use_scales(saved_scales)
        self.project.skeleton.resolve(self.project.origin_x + self.project.current_off_x,
                                       self.project.origin_y + self.project.current_off_y)
        return frames

    def _notify(self, text):
        """Esito di un'operazione: nel terminale e nel titolo della finestra."""
        # con l'ora, altrimenti un messaggio vecchio sembra appena comparso
        text = f"[{time.strftime('%H:%M:%S')}] {text}"
        print(text)
        pygame.display.set_caption(f"{self.TITLE} - {text}")

    def _export_player(self):
        """Riunisce le animazioni in player.spr, nell'ordine usato dal gioco."""
        by_name = {a.name: i for i, a in enumerate(self.project.animations)}
        found = {}
        for name, _ in self.PLAYER_LAYOUT:
            idx = by_name.get(name + "_r", by_name.get(name))
            if idx is not None and self.project.animations[idx].keyframes:
                found[name] = idx
        required = [n for n in ("stand", "walk") if n not in found]
        if required:
            self._notify("player.spr NON esportato, manca: " +
                         ", ".join(n + "_r" for n in required))
            return

        stand = self._animation_frames(found["stand"])[0]
        frames, missing, notes = [], [], []
        for name, count in self.PLAYER_LAYOUT:
            if name not in found:
                # il personaggio resta visibile, da fermo
                missing.append(name + "_r")
                frames += [stand] * (count or 0)
                continue
            src = self._animation_frames(found[name])
            if count is None:
                count = min(len(src), self.PLAYER_MAX_FRAMES - len(frames))
            if len(src) != count and name != "stand":
                notes.append(f"{name}: {len(src)} frame adattati a {count}")
            frames += [src[i * len(src) // count] for i in range(count)]

        # In coda il gioco sostituisce da solo i frame che non trova
        for name, count in reversed(self.PLAYER_LAYOUT):
            if name in found:
                break
            if count:
                del frames[-count:]

        out_path = self.assets_path / "player.spr"
        if out_path.exists():
            shutil.copy2(out_path, self.assets_path / "player.spr.bak")
        fps = self.project.animations[found["walk"]].fps
        if not SpriteFormat.save(str(out_path), frames, fps):
            self._notify("Errore: player.spr non salvato")
            return
        text = f"player.spr esportato ({len(frames)} frame, {fps} fps)"
        if notes:
            text += "; " + "; ".join(notes)
        if missing:
            text += "; da disegnare: " + ", ".join(missing)
        self._notify(text)

    # -- Animation/bone buttons --

    def _handle_anim_button(self, label):
        if label == "+":
            name = f"anim_{len(self.project.animations)}"
            from core.skeleton import Animation
            anim = Animation(name, total_frames=8, fps=9)
            self.project.animations.append(anim)
            self.current_anim_idx = len(self.project.animations) - 1
            self.dirty = True
        elif label == "-":
            if len(self.project.animations) > 1 and 0 <= self.current_anim_idx < len(self.project.animations):
                self.project.animations.pop(self.current_anim_idx)
                if self.current_anim_idx >= len(self.project.animations):
                    self.current_anim_idx = len(self.project.animations) - 1
                self.dirty = True
        elif label == "Dup":
            anim = self._current_animation()
            if anim:
                import copy
                dup = copy.deepcopy(anim)
                dup.name = anim.name + "_copy"
                self.project.animations.append(dup)
                self.current_anim_idx = len(self.project.animations) - 1
                self.dirty = True
        elif label == "Mirror":
            anim = self._current_animation()
            if anim:
                self._mirror_animation(anim)
        elif label == "Ren":
            anim = self._current_animation()
            if anim:
                self._editing_anim_name = True
                self._anim_name_text = anim.name
        elif label == "^":
            if self.current_anim_idx > 0:
                anims = self.project.animations
                anims[self.current_anim_idx], anims[self.current_anim_idx - 1] = \
                    anims[self.current_anim_idx - 1], anims[self.current_anim_idx]
                self.current_anim_idx -= 1
                self.dirty = True
        elif label == "v":
            anims = self.project.animations
            if self.current_anim_idx < len(anims) - 1:
                anims[self.current_anim_idx], anims[self.current_anim_idx + 1] = \
                    anims[self.current_anim_idx + 1], anims[self.current_anim_idx]
                self.current_anim_idx += 1
                self.dirty = True

    def _handle_binding_button(self, label):
        anim = self._current_animation()
        if not anim:
            return

        if label == "Attiva":
            # Activate bindings: populate from current parts list
            anim.part_bindings = []
            for part in self.project.parts:
                anim.part_bindings.append(
                    PartBinding(part.name, part.bone_name, False))
            self.current_binding_idx = 0 if anim.part_bindings else -1
            self.dirty = True
            return

        if label == "Reset":
            anim.part_bindings = None
            self.current_binding_idx = -1
            self.dirty = True
            return

        if anim.part_bindings is None:
            return

        if label == "+":
            # Add next unbound part from catalog
            bound_names = {b.part_name for b in anim.part_bindings}
            for part in self.project.parts:
                if part.name not in bound_names:
                    anim.part_bindings.append(
                        PartBinding(part.name, part.bone_name, False))
                    self.current_binding_idx = len(anim.part_bindings) - 1
                    self.dirty = True
                    return
            # All parts already bound - nothing to add

        elif label == "-":
            if 0 <= self.current_binding_idx < len(anim.part_bindings):
                anim.part_bindings.pop(self.current_binding_idx)
                if self.current_binding_idx >= len(anim.part_bindings):
                    self.current_binding_idx = len(anim.part_bindings) - 1
                self.dirty = True

        elif label == "Bone":
            if 0 <= self.current_binding_idx < len(anim.part_bindings):
                b = anim.part_bindings[self.current_binding_idx]
                # Cycle through available bones
                bone_names = list(self.project.skeleton.bones.keys())
                if b.bone_name in bone_names:
                    idx = (bone_names.index(b.bone_name) + 1) % len(bone_names)
                    b.bone_name = bone_names[idx]
                elif bone_names:
                    b.bone_name = bone_names[0]
                self.dirty = True

        elif label == "Flip":
            if 0 <= self.current_binding_idx < len(anim.part_bindings):
                b = anim.part_bindings[self.current_binding_idx]
                b.flip_h = not b.flip_h
                self.dirty = True

    def _mirror_animation(self, anim):
        """Create a horizontally mirrored animation by toggling flip_h.
        Same keyframes, same angles - the rendering flip handles everything."""
        import copy
        dup = copy.deepcopy(anim)

        # Determine mirrored name
        name = anim.name
        if name.endswith('_r'):
            dup.name = name[:-2] + '_l'
        elif name.endswith('_l'):
            dup.name = name[:-2] + '_r'
        else:
            dup.name = name + '_mirror'

        # Toggle the rendering flip
        dup.flip_h = not anim.flip_h

        self.project.animations.append(dup)
        self.current_anim_idx = len(self.project.animations) - 1
        self.dirty = True
        print(f"Mirror creato: {dup.name}")

    def _handle_bone_button(self, label):
        if label == "+Bone":
            parent_name = self.bone_editor.selected_bone or "root"
            existing = set(self.project.skeleton.bones.keys())
            idx = 0
            while f"bone_{idx}" in existing:
                idx += 1
            name = f"bone_{idx}"
            self.project.skeleton.add_bone(name, parent_name, length=8, angle=0, order=3)
            self.bone_editor.selected_bone = name
            self.dirty = True
        elif label == "-Bone":
            if self.bone_editor.selected_bone and self.bone_editor.selected_bone != "root":
                self.project.skeleton.remove_bone(self.bone_editor.selected_bone)
                for anim in self.project.animations:
                    anim.bone_lengths.pop(self.bone_editor.selected_bone, None)
                    for kf in anim.keyframes:
                        kf.bone_scales.pop(self.bone_editor.selected_bone, None)
                self.bone_editor.selected_bone = None
                self.dirty = True

    def _handle_bone_edit(self, key: str):
        sel = self.bone_editor.selected_bone
        if not sel or sel not in self.project.skeleton.bones:
            return
        bone = self.project.skeleton.bones[sel]
        self.project.skeleton.use_lengths(self._current_animation())

        if key == 'name':
            self._editing_bone_name = True
            self._bone_name_text = bone.name
            return

        if key in ('ox-', 'ox+', 'ox--', 'ox++', 'oy-', 'oy+', 'oy--', 'oy++'):
            kf = self._get_current_keyframe()
            if not kf:
                return
            if key == 'ox-':
                kf.offset_x -= 0.1
            elif key == 'ox+':
                kf.offset_x += 0.1
            elif key == 'ox--':
                kf.offset_x -= 1
            elif key == 'ox++':
                kf.offset_x += 1
            elif key == 'oy-':
                kf.offset_y -= 0.1
            elif key == 'oy+':
                kf.offset_y += 0.1
            elif key == 'oy--':
                kf.offset_y -= 1
            elif key == 'oy++':
                kf.offset_y += 1
            self.project.current_off_x = kf.offset_x
            self.project.current_off_y = kf.offset_y
        elif key == 'own_len':
            anim = self._current_animation()
            if anim:
                if sel in anim.bone_lengths:
                    del anim.bone_lengths[sel]      # torna a quella comune
                else:
                    anim.bone_lengths[sel] = bone.length
        elif key in ('sc-', 'sc+', 'sc--', 'sc++'):
            step = 0.1 if len(key) == 4 else 0.01
            if '-' in key:
                step = -step
            bone.scale = round(max(0.1, min(2.0, bone.scale + step)), 2)
        elif key == 'len-':
            bone.length = max(0.1, bone.length - 0.1)
        elif key == 'len+':
            bone.length += 0.1
        elif key == 'len--':
            bone.length = max(0.1, bone.length - 1)
        elif key == 'len++':
            bone.length += 1
        elif key == 'ang-':
            step = 0.1 if sel == "root" else 1
            bone.angle -= math.radians(step)
        elif key == 'ang+':
            step = 0.1 if sel == "root" else 1
            bone.angle += math.radians(step)
        elif key == 'ang--':
            step = 1 if sel == "root" else 10
            bone.angle -= math.radians(step)
        elif key == 'ang++':
            step = 1 if sel == "root" else 10
            bone.angle += math.radians(step)
        elif key == 'ord-':
            bone.order -= 1
        elif key == 'ord+':
            bone.order += 1
        self.project.skeleton.resolve(self.project.origin_x + self.project.current_off_x,
                                       self.project.origin_y + self.project.current_off_y)
        self._update_keyframe_from_bones()
        self.dirty = True

    def _commit_bone_name(self):
        """Commit bone rename."""
        if not self._editing_bone_name:
            return
        sel = self.bone_editor.selected_bone
        new_name = self._bone_name_text.strip()
        self._editing_bone_name = False
        self._bone_name_text = ""
        if not sel or not new_name or new_name == sel:
            return
        if new_name in self.project.skeleton.bones:
            return  # name already taken
        sk = self.project.skeleton
        bone = sk.bones[sel]
        # Update bone name
        bone.name = new_name
        del sk.bones[sel]
        sk.bones[new_name] = bone
        # Update parent references in children (children store parent object, so OK)
        # Update part bone_name references
        for part in self.project.parts:
            if part.bone_name == sel:
                part.bone_name = new_name
        # Update keyframe bone_angles references and part_bindings
        for anim in self.project.animations:
            if sel in anim.bone_lengths:
                anim.bone_lengths[new_name] = anim.bone_lengths.pop(sel)
            for kf in anim.keyframes:
                if sel in kf.bone_angles:
                    kf.bone_angles[new_name] = kf.bone_angles.pop(sel)
                if sel in kf.bone_scales:
                    kf.bone_scales[new_name] = kf.bone_scales.pop(sel)
            if anim.part_bindings:
                for b in anim.part_bindings:
                    if b.bone_name == sel:
                        b.bone_name = new_name
        self.bone_editor.selected_bone = new_name
        self.dirty = True

    def _commit_anim_name(self):
        """Commit animation rename."""
        if not self._editing_anim_name:
            return
        new_name = self._anim_name_text.strip()
        self._editing_anim_name = False
        self._anim_name_text = ""
        anim = self._current_animation()
        if anim and new_name and new_name != anim.name:
            anim.name = new_name
            self.dirty = True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Skeleton Animation Editor")
    parser.add_argument('--assets', type=str, default=None, help="Assets directory path")
    args = parser.parse_args()
    app = SkeletonEditorApp(assets_path=args.assets)
    app.run()


if __name__ == '__main__':
    main()
