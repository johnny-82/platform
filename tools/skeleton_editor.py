"""Skeleton Animation Editor - standalone tool for bone-based sprite animation."""

import pygame
import sys
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from core import VGAPalette, SpriteFormat, DrawingCanvas, SkeletonProject, SkeletonFormat
from editors.bone_editor import BoneEditor
from editors.part_editor import PartEditor
from editors.timeline_editor import TimelineEditor


class SkeletonEditorApp:
    """Main application for the skeleton animation editor."""

    WIDTH = 1920
    HEIGHT = 1080
    BG_COLOR = (40, 40, 40)
    TITLE = "Skeleton Animation Editor"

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

        # Panels
        # Layout: anim_list(200) | bone_canvas(700) | part_editor(400) | preview(remaining)
        # Bottom: bone_tree(200) | timeline(rest)
        self.bone_editor = BoneEditor(210, 30, 700, 600)
        self.part_editor = PartEditor(920, 30, 400, 600)
        self.timeline = TimelineEditor(210, 640, 1700, 280)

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

        # Preview
        self.preview_x = 1330
        self.preview_y = 30
        self.preview_zoom = 6

    def _load_palette(self):
        pal_file = self.assets_path / 'palette.pal'
        if pal_file.exists():
            self.palette.load(str(pal_file))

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
        while self.running:
            dt = self.clock.tick(60) / 1000.0
            self._handle_events()
            self._update(dt)
            self._render()
            pygame.display.flip()
        pygame.quit()

    def _update(self, dt: float):
        anim = self._current_animation()
        self.timeline.update(dt, anim)
        # Apply current pose to skeleton
        if anim:
            pose = anim.get_pose_at(self.timeline.current_frame)
            for bone_name, angle in pose.items():
                if bone_name in self.project.skeleton.bones:
                    self.project.skeleton.bones[bone_name].angle = angle
            self.project.skeleton.resolve(self.project.origin_x, self.project.origin_y)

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
        self.bone_editor.render(self.screen, self.project, pal)

        # Part editor
        self.part_editor.render(self.screen, self.project.parts,
                                self.project.skeleton.bones, pal)

        # Timeline
        self.timeline.render(self.screen, self._current_animation(),
                             self.project.skeleton)

        # Preview
        self._render_preview(pal)

    def _render_toolbar(self):
        self._toolbar_btn_rects = {}
        bx = 5
        by = 3
        for label, color in [
            ("Nuovo", (60, 80, 120)),
            ("Carica", (60, 100, 60)),
            ("Salva", (60, 100, 60)),
            ("Esporta .spr", (120, 100, 60)),
            ("Umanoide", (80, 80, 120)),
        ]:
            bw = max(60, self.font_btn.size(label)[0] + 16)
            rect = pygame.Rect(bx, by, bw, 24)
            self._toolbar_btn_rects[label] = rect
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))
            bx += bw + 4

        # File info
        fname = Path(self.skel_filepath).name if self.skel_filepath else "(nuovo)"
        dirty_mark = " *" if self.dirty else ""
        info = self.font_label.render(f"  {fname}{dirty_mark}", True, (180, 180, 180))
        self.screen.blit(info, (bx + 10, by + 4))

    def _render_anim_list(self):
        lx = 5
        ly = 30
        lw = 198
        panel = pygame.Rect(lx, ly, lw, 600)
        pygame.draw.rect(self.screen, (30, 30, 35), panel)
        pygame.draw.rect(self.screen, (80, 80, 80), panel, 1)

        title = self.font_label.render("Animazioni", True, (200, 200, 200))
        self.screen.blit(title, (lx + 5, ly + 3))

        self._anim_list_rects = []
        max_vis = 20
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
            lbl = f"{anim.name} ({anim.total_frames}f)"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            self.screen.blit(t, (rect.x + 4, rect.y + 3))

        # Buttons
        btn_y = ly + 24 + max_vis * 22 + 4
        btn_w = 35
        self._anim_btns = []
        for i, (label, color) in enumerate([
            ("+", (60, 120, 60)), ("-", (120, 60, 60)), ("Dup", (60, 80, 120)),
        ]):
            rect = pygame.Rect(lx + 3 + i * (btn_w + 3), btn_y, btn_w, 20)
            self._anim_btns.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))

    def _render_bone_tree(self):
        tx = 5
        ty = 640
        tw = 198
        th = 280
        panel = pygame.Rect(tx, ty, tw, th)
        pygame.draw.rect(self.screen, (30, 30, 35), panel)
        pygame.draw.rect(self.screen, (80, 80, 80), panel, 1)

        title = self.font_label.render("Ossa", True, (200, 200, 200))
        self.screen.blit(title, (tx + 5, ty + 3))

        self._bone_tree_rects = []
        ordered = self.project.skeleton.get_ordered_bones()
        for i, bone in enumerate(ordered):
            if i >= 22:
                break
            depth = self.project.skeleton.get_depth(bone)
            ry = ty + 24 + i * 18
            rect = pygame.Rect(tx + 3, ry, tw - 6, 16)
            self._bone_tree_rects.append((rect, bone.name))
            is_sel = bone.name == self.bone_editor.selected_bone
            bg = (60, 80, 120) if is_sel else (40, 40, 45)
            pygame.draw.rect(self.screen, bg, rect)
            indent = "  " * depth
            deg = math.degrees(bone.angle)
            lbl = f"{indent}{bone.name} ({deg:.0f}\u00b0)"
            t = self.font_small.render(lbl, True, (220, 220, 220))
            self.screen.blit(t, (rect.x + 3, rect.y + 1))

        # Add/remove bone buttons
        btn_y = ty + 24 + min(len(ordered), 22) * 18 + 4
        self._bone_btns = []
        for i, (label, color) in enumerate([
            ("+Bone", (60, 120, 60)), ("-Bone", (120, 60, 60)),
        ]):
            rect = pygame.Rect(tx + 3 + i * 55, btn_y, 52, 20)
            self._bone_btns.append((rect, label))
            pygame.draw.rect(self.screen, color, rect)
            pygame.draw.rect(self.screen, (120, 120, 120), rect, 1)
            t = self.font_small.render(label, True, (255, 255, 255))
            self.screen.blit(t, t.get_rect(center=rect.center))

    def _render_preview(self, palette_colors: list):
        """Render composited sprite preview."""
        px = self.preview_x
        py = self.preview_y
        title = self.font_label.render("Anteprima", True, (200, 200, 200))
        self.screen.blit(title, (px, py))

        anim = self._current_animation()
        frame_idx = self.timeline.current_frame
        if anim:
            frame_data = self.project.render_frame(self.current_anim_idx, frame_idx)
        else:
            frame_data = None

        preview_size = self.project.sprite_w * self.preview_zoom
        preview_rect = pygame.Rect(px, py + 20, preview_size, preview_size)
        pygame.draw.rect(self.screen, (20, 20, 25), preview_rect)

        if frame_data is not None and palette_colors:
            h, w = frame_data.shape
            canvas = DrawingCanvas(w, h, zoom=1)
            canvas.load_data(frame_data)
            cs = canvas.render(palette_colors)
            if cs:
                scaled = pygame.transform.scale(cs, (preview_size, preview_size))
                self.screen.blit(scaled, preview_rect)

        pygame.draw.rect(self.screen, (80, 80, 80), preview_rect, 1)

        # Preview at 1x too
        small_y = py + 20 + preview_size + 10
        self.font_small.render("1x:", True, (150, 150, 150))
        self.screen.blit(self.font_small.render("1x:", True, (150, 150, 150)), (px, small_y))
        if frame_data is not None and palette_colors:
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

    def _handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
                return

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
                return
        for rect, label in getattr(self, '_anim_btns', []):
            if rect.collidepoint(mx, my):
                self._handle_anim_button(label)
                return

        # Bone tree
        for rect, bone_name in self._bone_tree_rects:
            if rect.collidepoint(mx, my):
                self.bone_editor.selected_bone = bone_name
                return
        for rect, label in getattr(self, '_bone_btns', []):
            if rect.collidepoint(mx, my):
                self._handle_bone_button(label)
                return

        # Bone editor
        mods = pygame.key.get_mods()
        if self.bone_editor.handle_click(mx, my, self.project, mods):
            self.mouse_dragging = True
            self.drag_target = 'bone'
            self.dirty = True
            return

        # Part editor
        if self.part_editor.handle_click(mx, my, self.project.parts,
                                          self.project.skeleton.bones):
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

    def _handle_right_click(self, mx, my):
        if self.part_editor.handle_right_click(mx, my, self.project.parts):
            self.dirty = True

    def _handle_left_up(self):
        if self.drag_target == 'bone':
            self.bone_editor.handle_drag_end()
        elif self.drag_target == 'part':
            self.part_editor.handle_drag_end(self.project.parts)
        elif self.drag_target == 'timeline':
            self.timeline.handle_drag_end()
        self.mouse_dragging = False
        self.drag_target = None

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
        if self.bone_editor.handle_scroll(direction, mx, my):
            return
        anim = self._current_animation()
        if pygame.Rect(self.timeline.panel_x, self.timeline.panel_y,
                        self.timeline.panel_w, self.timeline.panel_h).collidepoint(mx, my):
            self.timeline.handle_scroll(direction, anim)
            return
        if pygame.Rect(self.part_editor.panel_x, self.part_editor.panel_y,
                        self.part_editor.panel_w, self.part_editor.panel_h).collidepoint(mx, my):
            self.part_editor.handle_scroll(direction, self.project.parts)
            return
        # Anim list scroll
        if mx < 210:
            max_scroll = max(0, len(self.project.animations) - 20)
            if direction > 0:
                self.anim_scroll = max(0, self.anim_scroll - 1)
            else:
                self.anim_scroll = min(max_scroll, self.anim_scroll + 1)

    def _handle_key(self, event):
        mods = pygame.key.get_mods()

        if event.key == pygame.K_ESCAPE:
            self.running = False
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
                    if bn != "root":
                        angles[bn] = bone.angle
                anim.add_keyframe(self.timeline.current_frame, angles)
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
        elif label == "Umanoide":
            self.project = SkeletonProject.create_humanoid()
            self.current_anim_idx = 0
            self.dirty = True

    def _save(self):
        if not self.skel_filepath:
            self.skel_filepath = str(self.assets_path / 'player.skel')
        if SkeletonFormat.save(self.skel_filepath, self.project):
            self.dirty = False
            print(f"Salvato: {self.skel_filepath}")

    def _load(self):
        # Try default path
        default = self.assets_path / 'player.skel'
        if default.exists():
            proj = SkeletonFormat.load(str(default))
            if proj:
                self.project = proj
                self.skel_filepath = str(default)
                self.current_anim_idx = 0
                self.dirty = False
                print(f"Caricato: {default}")

    def _export_spr(self):
        anim = self._current_animation()
        if not anim:
            print("Nessuna animazione da esportare")
            return
        frames = []
        # Save current bone state
        saved_angles = {bn: b.angle for bn, b in self.project.skeleton.bones.items()}
        for f in range(anim.total_frames):
            frame_data = self.project.render_frame(self.current_anim_idx, f)
            frames.append(frame_data)
        # Restore
        for bn, a in saved_angles.items():
            if bn in self.project.skeleton.bones:
                self.project.skeleton.bones[bn].angle = a
        out_path = str(self.assets_path / f"{anim.name}.spr")
        if SpriteFormat.save(out_path, frames, anim.fps):
            print(f"Esportato: {out_path} ({len(frames)} frames)")
        else:
            print(f"Errore esportazione: {out_path}")

    # -- Animation/bone buttons --

    def _handle_anim_button(self, label):
        if label == "+":
            name = f"anim_{len(self.project.animations)}"
            from core.skeleton import Animation
            anim = Animation(name, total_frames=8, fps=8)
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
                self.bone_editor.selected_bone = None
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
