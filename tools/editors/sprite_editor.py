"""Sprite editor for 32x32 multi-sprite, multi-frame sprites with animation preview"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple, List, Dict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, SpriteFormat, VGAPalette
from core.image_import import open_file_dialog, import_image


class SpriteEditor:
    """Multi-sprite editor with variable frame count and animation preview"""

    # Sprite constants
    SPRITE_SIZE = 32

    # Layout constants
    SPRITE_LIST_X = 30
    SPRITE_LIST_Y = 160
    SPRITE_LIST_W = 200
    SPRITE_LIST_ROW_H = 30
    SPRITE_LIST_VISIBLE = 20

    CANVAS_X = 260
    CANVAS_Y = 160
    CANVAS_ZOOM = 12

    TOOLBAR_X = CANVAS_X + SPRITE_SIZE * CANVAS_ZOOM + 30  # 674
    TOOLBAR_Y = CANVAS_Y

    MINI_PAL_SWATCH = 22
    MINI_PAL_SPACING = 1
    MINI_PAL_COLS = 16
    MINI_PAL_ROWS = 16
    MINI_PAL_X = TOOLBAR_X + 160
    MINI_PAL_Y = CANVAS_Y

    FRAME_STRIP_X = CANVAS_X
    FRAME_STRIP_Y = CANVAS_Y + SPRITE_SIZE * CANVAS_ZOOM + 50  # ~594
    FRAME_SIZE = 64
    FRAME_SPACING = 10
    FRAME_MAX_VISIBLE = 14

    ANIM_X = MINI_PAL_X
    ANIM_Y = FRAME_STRIP_Y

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

        # Multi-sprite data
        self.sprites: List[Dict] = []
        self.current_sprite = 0
        self.current_frame = 0
        self.sprite_scroll = 0

        # Canvas
        self.canvas = DrawingCanvas(self.SPRITE_SIZE, self.SPRITE_SIZE, zoom=self.CANVAS_ZOOM)

        # Drawing state
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1

        # Animation
        self.animation_playing = False
        self.animation_frame = 0.0
        self.animation_timer = 0.0

        # Frame strip scroll
        self.frame_scroll = 0

        # Sprite list rename state
        self.renaming_sprite = -1
        self.rename_text = ""
        self.rename_cursor = 0

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # Dirty flag
        self.dirty = False

    # ── Sprite data access ──────────────────────────────────────

    def _current_sprite_data(self) -> Optional[Dict]:
        if 0 <= self.current_sprite < len(self.sprites):
            return self.sprites[self.current_sprite]
        return None

    def _current_frames(self) -> List[np.ndarray]:
        s = self._current_sprite_data()
        return s['frames'] if s else []

    def _current_frame_data(self) -> Optional[np.ndarray]:
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            return frames[self.current_frame]
        return None

    def _get_sprite_size(self) -> Tuple[int, int]:
        """Get current sprite's pixel dimensions (w, h)"""
        s = self._current_sprite_data()
        if s:
            cols = s.get('cols', 1)
            rows = s.get('rows', 1)
            return (cols * self.SPRITE_SIZE, rows * self.SPRITE_SIZE)
        return (self.SPRITE_SIZE, self.SPRITE_SIZE)

    def _calc_zoom(self, pw: int, ph: int) -> int:
        """Calculate zoom to fit canvas in ~256px"""
        return max(1, 256 // max(pw, ph))

    def _sync_canvas_to_frame(self):
        """Load current frame into canvas"""
        pw, ph = self._get_sprite_size()
        zoom = self._calc_zoom(pw, ph)
        self.canvas = DrawingCanvas(pw, ph, zoom=zoom)
        frame = self._current_frame_data()
        if frame is not None:
            self.canvas.load_data(frame)
        else:
            self.canvas.clear(0xFF)

    def _sync_frame_from_canvas(self):
        """Save canvas back to current frame"""
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            frames[self.current_frame] = self.canvas.copy_data()

    def _resize_sprite_frames(self, new_cols: int, new_rows: int):
        """Resize all frames of current sprite to new block dimensions"""
        s = self._current_sprite_data()
        if not s:
            return
        self._sync_frame_from_canvas()
        new_w = new_cols * self.SPRITE_SIZE
        new_h = new_rows * self.SPRITE_SIZE
        new_frames = []
        for old_frame in s['frames']:
            new_frame = np.full((new_h, new_w), 0xFF, dtype=np.uint8)
            copy_h = min(old_frame.shape[0], new_h)
            copy_w = min(old_frame.shape[1], new_w)
            new_frame[:copy_h, :copy_w] = old_frame[:copy_h, :copy_w]
            new_frames.append(new_frame)
        s['frames'] = new_frames
        s['cols'] = new_cols
        s['rows'] = new_rows
        self._sync_canvas_to_frame()
        self.dirty = True

    # ── Sprite operations ───────────────────────────────────────

    def add_sprite(self, name: str = "sprite"):
        """Add a new sprite with one empty frame"""
        # Ensure unique name
        existing = {s['name'] for s in self.sprites}
        base_name = name
        counter = 1
        while name in existing:
            name = f"{base_name}_{counter}"
            counter += 1

        empty_frame = np.full((self.SPRITE_SIZE, self.SPRITE_SIZE), 0xFF, dtype=np.uint8)
        self.sprites.append({
            'name': name,
            'frames': [empty_frame],
            'fps': 10,
            'flags': 0,
            'cols': 1,
            'rows': 1,
        })
        self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._sync_canvas_to_frame()
        self.dirty = True
        print(f"✓ New sprite: {name}")

    def delete_sprite(self):
        """Delete current sprite"""
        if len(self.sprites) <= 1:
            return
        name = self.sprites[self.current_sprite]['name']
        self.sprites.pop(self.current_sprite)
        if self.current_sprite >= len(self.sprites):
            self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._sync_canvas_to_frame()
        self.dirty = True
        print(f"✓ Deleted sprite: {name}")

    def duplicate_sprite(self):
        """Duplicate current sprite with all frames"""
        s = self._current_sprite_data()
        if not s:
            return
        new_frames = [f.copy() for f in s['frames']]
        self.sprites.append({
            'name': s['name'] + '_copy',
            'frames': new_frames,
            'fps': s['fps'],
            'flags': s['flags'],
            'cols': s.get('cols', 1),
            'rows': s.get('rows', 1),
        })
        self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._sync_canvas_to_frame()
        self.dirty = True
        print(f"✓ Duplicated sprite: {s['name']}")

    def select_sprite(self, idx: int):
        """Select a sprite by index"""
        if not (0 <= idx < len(self.sprites)):
            return
        self._sync_frame_from_canvas()
        self.current_sprite = idx
        self.current_frame = 0
        self.frame_scroll = 0
        self._sync_canvas_to_frame()
        self.animation_frame = 0.0

    def rename_sprite(self, new_name: str):
        """Rename current sprite"""
        s = self._current_sprite_data()
        if s and new_name.strip():
            s['name'] = new_name.strip()
            self.dirty = True

    # ── Frame operations ────────────────────────────────────────

    def select_frame(self, idx: int):
        """Select a frame for editing"""
        frames = self._current_frames()
        if not (0 <= idx < len(frames)):
            return
        self._sync_frame_from_canvas()
        self.current_frame = idx
        self._sync_canvas_to_frame()

    def add_frame(self):
        """Add empty frame after current"""
        frames = self._current_frames()
        if not frames:
            return
        pw, ph = self._get_sprite_size()
        empty = np.full((ph, pw), 0xFF, dtype=np.uint8)
        self._sync_frame_from_canvas()
        frames.insert(self.current_frame + 1, empty)
        self.current_frame += 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def delete_frame(self):
        """Delete current frame (min 1 frame)"""
        frames = self._current_frames()
        if len(frames) <= 1:
            return
        self._sync_frame_from_canvas()
        frames.pop(self.current_frame)
        if self.current_frame >= len(frames):
            self.current_frame = len(frames) - 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def clone_frame(self):
        """Clone current frame and insert after"""
        frames = self._current_frames()
        if not frames:
            return
        self._sync_frame_from_canvas()
        clone = frames[self.current_frame].copy()
        frames.insert(self.current_frame + 1, clone)
        self.current_frame += 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def mirror_h(self):
        """Flip current frame horizontally"""
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.fliplr(frames[self.current_frame])
            self._sync_canvas_to_frame()
            self.dirty = True

    def mirror_v(self):
        """Flip current frame vertically"""
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.flipud(frames[self.current_frame])
            self._sync_canvas_to_frame()
            self.dirty = True

    def move_frame(self, delta: int):
        """Move current frame left (-1) or right (+1)"""
        frames = self._current_frames()
        new_idx = self.current_frame + delta
        if not (0 <= new_idx < len(frames)):
            return
        self._sync_frame_from_canvas()
        frames[self.current_frame], frames[new_idx] = frames[new_idx], frames[self.current_frame]
        self.current_frame = new_idx
        self._sync_canvas_to_frame()
        self.dirty = True

    def clear_frame(self):
        """Clear current frame to transparent"""
        self.canvas.clear(0xFF)
        self._sync_frame_from_canvas()
        self.dirty = True

    def shift_frame(self, dx: int, dy: int) -> None:
        """Shift current frame pixels by (dx, dy) with wrap-around"""
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.roll(frames[self.current_frame], dy, axis=0)
            frames[self.current_frame] = np.roll(frames[self.current_frame], dx, axis=1)
            self._sync_canvas_to_frame()
            self.dirty = True

    # ── Load / Save ─────────────────────────────────────────────

    def load_sprites(self, assets_path: Path):
        """Load all .spr files from assets directory"""
        self.sprites.clear()
        spr_files = sorted(assets_path.glob('*.spr'))
        for spr_file in spr_files:
            data = SpriteFormat.load(str(spr_file))
            if data:
                w = data.get('width', self.SPRITE_SIZE)
                h = data.get('height', self.SPRITE_SIZE)
                self.sprites.append({
                    'name': spr_file.stem,
                    'frames': data['frames'],
                    'fps': data['fps'],
                    'flags': data['flags'],
                    'cols': max(1, w // self.SPRITE_SIZE),
                    'rows': max(1, h // self.SPRITE_SIZE),
                })

        if self.sprites:
            self.current_sprite = 0
            self.current_frame = 0
            self._sync_canvas_to_frame()
            print(f"✓ Loaded {len(self.sprites)} sprite(s)")

    def migrate_old_frames(self, assets_path: Path):
        """Migrate old spr1-4.raw to player.spr if no .spr files exist"""
        from core import RawSpriteFormat
        spr_files = list(assets_path.glob('*.spr'))
        if spr_files:
            return False  # Already have .spr files

        frames = []
        for i in range(4):
            raw_file = assets_path / f'spr{i+1}.raw'
            if raw_file.exists():
                data = RawSpriteFormat.load(str(raw_file))
                if data is not None:
                    frames.append(data)

        if not frames:
            return False

        self.sprites.append({
            'name': 'player',
            'frames': frames,
            'fps': 10,
            'flags': 0,
            'cols': 1,
            'rows': 1,
        })
        self.current_sprite = 0
        self.current_frame = 0
        self._sync_canvas_to_frame()

        # Save as .spr
        out_path = str(assets_path / 'player.spr')
        SpriteFormat.save(out_path, frames, fps=10)
        print(f"✓ Migrated spr1-4.raw → player.spr ({len(frames)} frames)")
        return True

    def save_all(self, assets_path: Path) -> bool:
        """Save all sprites to .spr files"""
        self._sync_frame_from_canvas()
        ok = True
        for sprite in self.sprites:
            filepath = str(assets_path / f"{sprite['name']}.spr")
            if not SpriteFormat.save(filepath, sprite['frames'], sprite['fps'], sprite['flags']):
                ok = False
        if ok:
            self.dirty = False
        return ok

    def save_current(self, assets_path: Path) -> bool:
        """Save only the current sprite"""
        self._sync_frame_from_canvas()
        s = self._current_sprite_data()
        if not s:
            return False
        filepath = str(assets_path / f"{s['name']}.spr")
        result = SpriteFormat.save(filepath, s['frames'], s['fps'], s['flags'])
        if result:
            self.dirty = False
        return result

    # ── Animation ───────────────────────────────────────────────

    def update_animation(self, dt: float):
        if self.animation_playing:
            s = self._current_sprite_data()
            if not s or len(s['frames']) < 2:
                return
            fps = max(1, s['fps'])
            self.animation_timer += dt
            frame_dur = 1.0 / fps
            if self.animation_timer >= frame_dur:
                self.animation_timer -= frame_dur
                self.animation_frame += 1.0

    # ── Rendering ───────────────────────────────────────────────

    def render(self, surface: pygame.Surface, palette_colors: list) -> None:
        self._render_sprite_list(surface)
        self._render_canvas(surface, palette_colors)
        self._render_toolbar(surface)
        self._render_mini_palette(surface, palette_colors)
        self._render_frame_strip(surface, palette_colors)
        self._render_animation_preview(surface, palette_colors)

    def _render_sprite_list(self, surface: pygame.Surface):
        """Render sprite list panel on the left"""
        # Panel background
        panel_h = self.SPRITE_LIST_VISIBLE * self.SPRITE_LIST_ROW_H + 60
        panel_rect = pygame.Rect(self.SPRITE_LIST_X - 5, self.SPRITE_LIST_Y - 25, self.SPRITE_LIST_W + 10, panel_h)
        pygame.draw.rect(surface, self.COLOR_PANEL_BG, panel_rect)
        pygame.draw.rect(surface, (80, 80, 80), panel_rect, 1)

        # Title
        title = self.font_small.render("Sprites", True, self.COLOR_TEXT)
        surface.blit(title, (self.SPRITE_LIST_X, self.SPRITE_LIST_Y - 20))

        # Sprite entries
        self._sprite_list_rects = []
        for i in range(self.SPRITE_LIST_VISIBLE):
            idx = self.sprite_scroll + i
            if idx >= len(self.sprites):
                break

            y = self.SPRITE_LIST_Y + i * self.SPRITE_LIST_ROW_H
            rect = pygame.Rect(self.SPRITE_LIST_X, y, self.SPRITE_LIST_W, self.SPRITE_LIST_ROW_H - 2)
            self._sprite_list_rects.append((rect, idx))

            # Background
            if idx == self.current_sprite:
                bg = (60, 80, 120)
            else:
                bg = (45, 45, 50) if i % 2 == 0 else (40, 40, 45)
            pygame.draw.rect(surface, bg, rect)

            # Selection indicator
            if idx == self.current_sprite:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 1)

            # Name (or rename field)
            if idx == self.renaming_sprite:
                display = self.rename_text[:self.rename_cursor] + "|" + self.rename_text[self.rename_cursor:]
                text = self.font_label.render(display, True, (255, 255, 100))
            else:
                s = self.sprites[idx]
                bc = s.get('cols', 1)
                br = s.get('rows', 1)
                blk = f" {bc}x{br}" if bc > 1 or br > 1 else ""
                label = f"{s['name']} ({len(s['frames'])}f{blk})"
                text = self.font_label.render(label, True, (220, 220, 220))
            surface.blit(text, (rect.x + 5, rect.y + 5))

        # Buttons: [+] [x] [Dup]
        btn_y = self.SPRITE_LIST_Y + self.SPRITE_LIST_VISIBLE * self.SPRITE_LIST_ROW_H + 5
        btn_w = 45
        self.btn_spr_add = pygame.Rect(self.SPRITE_LIST_X, btn_y, btn_w, 22)
        self.btn_spr_del = pygame.Rect(self.SPRITE_LIST_X + btn_w + 5, btn_y, btn_w, 22)
        self.btn_spr_dup = pygame.Rect(self.SPRITE_LIST_X + (btn_w + 5) * 2, btn_y, btn_w, 22)

        for btn, label, color in [
            (self.btn_spr_add, "+", (60, 120, 60)),
            (self.btn_spr_del, "x", (120, 60, 60)),
            (self.btn_spr_dup, "Dup", (60, 80, 120)),
        ]:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list):
        """Render sprite editing canvas"""
        s = self._current_sprite_data()
        name = s['name'] if s else '---'
        fc = len(s['frames']) if s else 0
        cols = s.get('cols', 1) if s else 1
        rows = s.get('rows', 1) if s else 1

        if cols > 1 or rows > 1:
            title_str = f"{name} - Frame {self.current_frame + 1}/{fc} [{cols}x{rows} blocchi]"
        else:
            title_str = f"{name} - Frame {self.current_frame + 1}/{fc}"
        title = self.font_small.render(title_str, True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        zoom = self.canvas.zoom
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)
            grid_canvas = self.canvas.render_grid(canvas_surface, zoom, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

            # Draw block separation lines for multi-block sprites
            if cols > 1 or rows > 1:
                sep_surface = pygame.Surface(canvas_surface.get_size(), pygame.SRCALPHA)
                block_px = self.SPRITE_SIZE * zoom
                for c in range(1, cols):
                    x = c * block_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (x, 0), (x, canvas_surface.get_height()), 2)
                for r in range(1, rows):
                    y = r * block_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (0, y), (canvas_surface.get_width(), y), 2)
                surface.blit(sep_surface, canvas_rect)

    def _render_toolbar(self, surface: pygame.Surface):
        """Render tool buttons and multi-frame controls"""
        tools_text = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(tools_text, (self.TOOLBAR_X, self.TOOLBAR_Y))

        for i, tool_name in enumerate(self.TOOLS):
            x = self.TOOLBAR_X
            y = self.TOOLBAR_Y + 20 + i * 35
            rect = pygame.Rect(x, y, 100, 25)

            if i == self.current_tool:
                pygame.draw.rect(surface, (100, 150, 255), rect)
                pygame.draw.rect(surface, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(surface, (60, 60, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)

            text = self.font_label.render(tool_name, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

        # Current color
        color_y = self.TOOLBAR_Y + 20 + len(self.TOOLS) * 35 + 10
        color_text = self.font_label.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(color_text, (self.TOOLBAR_X, color_y))

        if self.current_color < len(self.palette.colors):
            color = self.palette.get_pygame_color(self.current_color)
            if color:
                cr = pygame.Rect(self.TOOLBAR_X + 60, color_y, 20, 20)
                pygame.draw.rect(surface, color, cr)
                pygame.draw.rect(surface, (200, 200, 200), cr, 1)

        # Block size controls (per-sprite property)
        s = self._current_sprite_data()
        cur_cols = s.get('cols', 1) if s else 1
        cur_rows = s.get('rows', 1) if s else 1

        mx = self.TOOLBAR_X
        my = color_y + 30
        label = self.font_label.render("Blocchi:", True, self.COLOR_TEXT)
        surface.blit(label, (mx, my))

        btn_sz = 20
        # C controls: [C: -] N [+]
        cl = self.font_label.render("C:", True, self.COLOR_TEXT)
        surface.blit(cl, (mx, my + 18))
        self.btn_bc_minus = pygame.Rect(mx + 18, my + 16, btn_sz, btn_sz)
        self.btn_bc_plus = pygame.Rect(mx + 58, my + 16, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_bc_minus, "-"), (self.btn_bc_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        cv = self.font_btn.render(str(cur_cols), True, (255, 255, 255))
        surface.blit(cv, cv.get_rect(center=(mx + 46, my + 26)))

        # R controls: [R: -] N [+]
        rl = self.font_label.render("R:", True, self.COLOR_TEXT)
        surface.blit(rl, (mx, my + 40))
        self.btn_br_minus = pygame.Rect(mx + 18, my + 38, btn_sz, btn_sz)
        self.btn_br_plus = pygame.Rect(mx + 58, my + 38, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_br_minus, "-"), (self.btn_br_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        rv = self.font_btn.render(str(cur_rows), True, (255, 255, 255))
        surface.blit(rv, rv.get_rect(center=(mx + 46, my + 48)))

        # Import image button
        self.btn_import_img = pygame.Rect(mx, my + 68, 100, 26)
        pygame.draw.rect(surface, (80, 100, 60), self.btn_import_img)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_import_img, 1)
        t = self.font_btn.render("Importa IMG", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_import_img.center))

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

    def _render_frame_strip(self, surface: pygame.Surface, palette_colors: list):
        """Render frame strip with action buttons"""
        frames = self._current_frames()
        title = self.font_small.render(f"Frames ({len(frames)})", True, self.COLOR_TEXT)
        surface.blit(title, (self.FRAME_STRIP_X, self.FRAME_STRIP_Y - 20))

        # Frame thumbnails
        self._frame_rects = []
        for i in range(self.FRAME_MAX_VISIBLE):
            idx = self.frame_scroll + i
            if idx >= len(frames):
                break

            x = self.FRAME_STRIP_X + i * (self.FRAME_SIZE + self.FRAME_SPACING)
            y = self.FRAME_STRIP_Y

            # Render frame thumbnail (use actual frame dimensions)
            fh, fw = frames[idx].shape
            fc = DrawingCanvas(fw, fh, zoom=1)
            fc.load_data(frames[idx])
            fs = fc.render(palette_colors)
            scaled = pygame.transform.scale(fs, (self.FRAME_SIZE, self.FRAME_SIZE))
            surface.blit(scaled, (x, y))

            rect = pygame.Rect(x, y, self.FRAME_SIZE, self.FRAME_SIZE)
            self._frame_rects.append((rect, idx))

            # Selection indicator
            if idx == self.current_frame:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 1)

            # Frame number
            num = self.font_label.render(str(idx + 1), True, self.COLOR_TEXT)
            surface.blit(num, num.get_rect(center=(x + self.FRAME_SIZE // 2, y + self.FRAME_SIZE + 8)))

        # Scroll hint
        if len(frames) > self.FRAME_MAX_VISIBLE:
            hint = self.font_label.render(
                f"Scroll: {self.frame_scroll + 1}-{min(self.frame_scroll + self.FRAME_MAX_VISIBLE, len(frames))}/{len(frames)}",
                True, (100, 100, 100)
            )
            surface.blit(hint, (self.FRAME_STRIP_X, self.FRAME_STRIP_Y + self.FRAME_SIZE + 18))

        # Frame action buttons
        btn_y = self.FRAME_STRIP_Y + self.FRAME_SIZE + 30
        btn_w = 35
        btn_h = 20
        gap = 3

        buttons = [
            ("+", (60, 120, 60)),
            ("x", (120, 60, 60)),
            ("Dup", (60, 80, 120)),
            ("<>", (100, 100, 60)),
            ("UD", (100, 60, 100)),
            ("<", (80, 80, 80)),
            (">", (80, 80, 80)),
            ("S<", (70, 70, 90)),
            ("S^", (70, 70, 90)),
            ("Sv", (70, 70, 90)),
            ("S>", (70, 70, 90)),
        ]

        self._frame_btn_rects = []
        for i, (label, color) in enumerate(buttons):
            bx = self.FRAME_STRIP_X + i * (btn_w + gap)
            rect = pygame.Rect(bx, btn_y, btn_w, btn_h)
            self._frame_btn_rects.append(rect)
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

    def _render_animation_preview(self, surface: pygame.Surface, palette_colors: list):
        """Render animation preview"""
        s = self._current_sprite_data()
        if not s:
            return

        title = self.font_small.render("Animation", True, self.COLOR_TEXT)
        surface.blit(title, (self.ANIM_X, self.ANIM_Y - 20))

        frames = s['frames']
        if frames:
            frame_idx = int(self.animation_frame) % len(frames)
            fh, fw = frames[frame_idx].shape
            fc = DrawingCanvas(fw, fh, zoom=1)
            fc.load_data(frames[frame_idx])
            fs = fc.render(palette_colors)
            # Scale to fit ~96px max dimension
            scale = max(1, 96 // max(fw, fh))
            scaled = pygame.transform.scale(fs, (fw * scale, fh * scale))
            surface.blit(scaled, (self.ANIM_X, self.ANIM_Y))

        # FPS display
        fps_text = self.font_label.render(f"FPS: {s['fps']}", True, self.COLOR_TEXT)
        surface.blit(fps_text, (self.ANIM_X, self.ANIM_Y + 100))

        status = "Playing" if self.animation_playing else "Stopped"
        sc = (0, 255, 0) if self.animation_playing else (200, 100, 100)
        surface.blit(self.font_label.render(status, True, sc), (self.ANIM_X + 60, self.ANIM_Y + 100))

        # Play/Stop buttons
        self.btn_play = pygame.Rect(self.ANIM_X, self.ANIM_Y + 118, 45, 22)
        self.btn_stop = pygame.Rect(self.ANIM_X + 50, self.ANIM_Y + 118, 45, 22)
        self.btn_fps_down = pygame.Rect(self.ANIM_X, self.ANIM_Y + 145, 30, 20)
        self.btn_fps_up = pygame.Rect(self.ANIM_X + 65, self.ANIM_Y + 145, 30, 20)

        for btn, label, color in [
            (self.btn_play, "Play", (60, 120, 60)),
            (self.btn_stop, "Stop", (120, 60, 60)),
            (self.btn_fps_down, "-", (80, 80, 80)),
            (self.btn_fps_up, "+", (80, 80, 80)),
        ]:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        fps_label = self.font_label.render(f"{s['fps']}", True, self.COLOR_TEXT)
        surface.blit(fps_label, (self.ANIM_X + 38, self.ANIM_Y + 148))

    # ── Click handling ──────────────────────────────────────────

    def _import_image(self):
        """Import an image as the current frame"""
        filepath = open_file_dialog("Importa immagine per sprite")
        if not filepath:
            return

        s = self._current_sprite_data()
        if not s:
            return

        # Get image dimensions to auto-size block grid
        try:
            surface = pygame.image.load(filepath)
            iw, ih = surface.get_size()
        except Exception as e:
            print(f"Errore caricamento: {e}")
            return

        new_cols = min(4, max(1, (iw + self.SPRITE_SIZE - 1) // self.SPRITE_SIZE))
        new_rows = min(4, max(1, (ih + self.SPRITE_SIZE - 1) // self.SPRITE_SIZE))

        cur_cols = s.get('cols', 1)
        cur_rows = s.get('rows', 1)

        # Auto-resize sprite blocks if needed
        if new_cols != cur_cols or new_rows != cur_rows:
            self._resize_sprite_frames(new_cols, new_rows)

        # Import at exact target size with transparency
        tw = new_cols * self.SPRITE_SIZE
        th = new_rows * self.SPRITE_SIZE
        indexed = import_image(filepath, self.palette, target_w=tw, target_h=th,
                               use_alpha=True, transparent_idx=0xFF)
        if indexed is None:
            return

        # Set as current frame
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            frames[self.current_frame] = indexed
            self._sync_canvas_to_frame()
            self.dirty = True
            print(f"Immagine importata nel frame {self.current_frame + 1} ({new_cols}x{new_rows} blocchi)")

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        # Rename mode: clicking outside finishes rename
        if self.renaming_sprite >= 0:
            self._finish_rename()

        # Check import button
        if hasattr(self, 'btn_import_img') and self.btn_import_img.collidepoint(mouse_x, mouse_y):
            self._import_image()
            return

        self._handle_block_size_click(mouse_x, mouse_y)
        self._handle_sprite_list_click(mouse_x, mouse_y)
        self._handle_canvas_click(mouse_x, mouse_y)
        self._handle_tool_click(mouse_x, mouse_y)
        self._handle_mini_palette_click(mouse_x, mouse_y)
        self._handle_frame_strip_click(mouse_x, mouse_y)
        self._handle_frame_buttons_click(mouse_x, mouse_y)
        self._handle_anim_buttons_click(mouse_x, mouse_y)

    def _handle_block_size_click(self, mx, my):
        """Handle clicks on block size C/R buttons - resizes sprite frames"""
        if not hasattr(self, 'btn_bc_minus'):
            return
        s = self._current_sprite_data()
        if not s:
            return
        cur_cols = s.get('cols', 1)
        cur_rows = s.get('rows', 1)
        if self.btn_bc_minus.collidepoint(mx, my) and cur_cols > 1:
            self._resize_sprite_frames(cur_cols - 1, cur_rows)
        elif self.btn_bc_plus.collidepoint(mx, my) and cur_cols < 4:
            self._resize_sprite_frames(cur_cols + 1, cur_rows)
        elif self.btn_br_minus.collidepoint(mx, my) and cur_rows > 1:
            self._resize_sprite_frames(cur_cols, cur_rows - 1)
        elif self.btn_br_plus.collidepoint(mx, my) and cur_rows < 4:
            self._resize_sprite_frames(cur_cols, cur_rows + 1)

    def _handle_sprite_list_click(self, mx, my):
        # Sprite buttons
        if hasattr(self, 'btn_spr_add') and self.btn_spr_add.collidepoint(mx, my):
            self.add_sprite("sprite")
            return
        if hasattr(self, 'btn_spr_del') and self.btn_spr_del.collidepoint(mx, my):
            self.delete_sprite()
            return
        if hasattr(self, 'btn_spr_dup') and self.btn_spr_dup.collidepoint(mx, my):
            self.duplicate_sprite()
            return

        # Sprite list entries
        if not hasattr(self, '_sprite_list_rects'):
            return
        for rect, idx in self._sprite_list_rects:
            if rect.collidepoint(mx, my):
                if idx == self.current_sprite:
                    # Double-click style: start rename
                    self.renaming_sprite = idx
                    self.rename_text = self.sprites[idx]['name']
                    self.rename_cursor = len(self.rename_text)
                else:
                    self.select_sprite(idx)
                return

    def _handle_canvas_click(self, mx, my):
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
            self.canvas.set_pixel(pixel_x, pixel_y, 0xFF)

        self._sync_frame_from_canvas()
        self.dirty = True

    def _handle_tool_click(self, mx, my):
        for i in range(len(self.TOOLS)):
            x = self.TOOLBAR_X
            y = self.TOOLBAR_Y + 20 + i * 35
            rect = pygame.Rect(x, y, 100, 25)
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

    def _handle_frame_strip_click(self, mx, my):
        if not hasattr(self, '_frame_rects'):
            return
        for rect, idx in self._frame_rects:
            if rect.collidepoint(mx, my):
                self.select_frame(idx)
                return

    def _handle_frame_buttons_click(self, mx, my):
        if not hasattr(self, '_frame_btn_rects') or len(self._frame_btn_rects) < 7:
            return
        # [+] [x] [Dup] [<>] [UD] [<] [>] [S<] [S^] [Sv] [S>]
        if self._frame_btn_rects[0].collidepoint(mx, my):
            self.add_frame()
        elif self._frame_btn_rects[1].collidepoint(mx, my):
            self.delete_frame()
        elif self._frame_btn_rects[2].collidepoint(mx, my):
            self.clone_frame()
        elif self._frame_btn_rects[3].collidepoint(mx, my):
            self.mirror_h()
        elif self._frame_btn_rects[4].collidepoint(mx, my):
            self.mirror_v()
        elif self._frame_btn_rects[5].collidepoint(mx, my):
            self.move_frame(-1)
        elif self._frame_btn_rects[6].collidepoint(mx, my):
            self.move_frame(1)
        elif len(self._frame_btn_rects) > 7 and self._frame_btn_rects[7].collidepoint(mx, my):
            self.shift_frame(-1, 0)
        elif len(self._frame_btn_rects) > 8 and self._frame_btn_rects[8].collidepoint(mx, my):
            self.shift_frame(0, -1)
        elif len(self._frame_btn_rects) > 9 and self._frame_btn_rects[9].collidepoint(mx, my):
            self.shift_frame(0, 1)
        elif len(self._frame_btn_rects) > 10 and self._frame_btn_rects[10].collidepoint(mx, my):
            self.shift_frame(1, 0)

    def _handle_anim_buttons_click(self, mx, my):
        s = self._current_sprite_data()
        if not s:
            return
        if hasattr(self, 'btn_play') and self.btn_play.collidepoint(mx, my):
            self.animation_playing = True
        elif hasattr(self, 'btn_stop') and self.btn_stop.collidepoint(mx, my):
            self.animation_playing = False
        elif hasattr(self, 'btn_fps_down') and self.btn_fps_down.collidepoint(mx, my):
            s['fps'] = max(1, s['fps'] - 1)
            self.dirty = True
        elif hasattr(self, 'btn_fps_up') and self.btn_fps_up.collidepoint(mx, my):
            s['fps'] = min(30, s['fps'] + 1)
            self.dirty = True

    def handle_drag(self, mx, my):
        if self.current_tool in [self.TOOL_PENCIL, self.TOOL_ERASER]:
            pixel_x, pixel_y = self.canvas.screen_to_pixel(mx, my, self.CANVAS_X, self.CANVAS_Y)
            if 0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height:
                color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0xFF
                self.canvas.set_pixel(pixel_x, pixel_y, color)
                self._sync_frame_from_canvas()
                self.dirty = True

    def handle_scroll(self, direction: int):
        """Handle mouse wheel for frame strip scroll"""
        frames = self._current_frames()
        max_scroll = max(0, len(frames) - self.FRAME_MAX_VISIBLE)
        if direction > 0:
            self.frame_scroll = max(0, self.frame_scroll - 1)
        else:
            self.frame_scroll = min(max_scroll, self.frame_scroll + 1)

    # ── Keyboard ────────────────────────────────────────────────

    def handle_key(self, event) -> bool:
        """Handle keyboard event. Returns True if consumed."""
        # Rename mode
        if self.renaming_sprite >= 0:
            self._handle_rename_key(event)
            return True
        return False

    def _handle_rename_key(self, event):
        if event.key == pygame.K_RETURN:
            self._finish_rename()
        elif event.key == pygame.K_ESCAPE:
            self.renaming_sprite = -1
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
        if self.renaming_sprite >= 0 and self.rename_text.strip():
            self.sprites[self.renaming_sprite]['name'] = self.rename_text.strip()
            self.dirty = True
        self.renaming_sprite = -1

    def increment_color(self, delta: int):
        self.current_color = (self.current_color + delta) % 256
