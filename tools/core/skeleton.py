"""Skeleton animation data structures: bones, parts, keyframes, animations."""

import math
import numpy as np
from typing import Optional, Dict, List, Tuple


class Bone:
    """A single bone in the skeleton tree.

    base_length vale per tutte le animazioni; quella in uso può avere una
    lunghezza propria (Animation.bone_lengths), che la sostituisce."""

    _own: Dict[str, float] = {}     # lunghezze proprie dell'animazione in uso

    @property
    def length(self) -> float:
        return self._own.get(self.name, self.base_length)

    @length.setter
    def length(self, value: float):
        if self.name in self._own:
            self._own[self.name] = value
        else:
            self.base_length = value

    def __init__(self, name: str, length: float = 10.0, angle: float = 0.0,
                 order: int = 0, parent: Optional['Bone'] = None):
        self.name = name
        self.base_length = length
        self.scale = 1.0            # scorcio del fotogramma: accorcia osso e parti
        self.angle = angle          # relative to parent (radians)
        self.order = order          # draw z-order
        self.parent = parent
        self.children: List['Bone'] = []
        # Computed by resolve()
        self.world_x = 0.0
        self.world_y = 0.0
        self.world_angle = 0.0

    def endpoint(self) -> Tuple[float, float]:
        """Tip position of this bone (where children attach)."""
        reach = self.length * self.scale
        return (self.world_x + math.cos(self.world_angle) * reach,
                self.world_y + math.sin(self.world_angle) * reach)


class Skeleton:
    """Tree of bones with resolve/manipulation."""

    def __init__(self, name: str = "skeleton"):
        self.name = name
        self.root = Bone("root", length=0, angle=0, order=0)
        self.bones: Dict[str, Bone] = {"root": self.root}

    def add_bone(self, name: str, parent_name: str, length: float = 10.0,
                 angle: float = 0.0, order: int = 0) -> Optional[Bone]:
        if name in self.bones or parent_name not in self.bones:
            return None
        parent = self.bones[parent_name]
        bone = Bone(name, length, angle, order, parent)
        parent.children.append(bone)
        self.bones[name] = bone
        return bone

    def remove_bone(self, name: str) -> bool:
        if name == "root" or name not in self.bones:
            return False
        bone = self.bones[name]
        parent = bone.parent
        if parent:
            parent.children.remove(bone)
            # Reparent children
            for child in bone.children:
                child.parent = parent
                parent.children.append(child)
        del self.bones[name]
        return True

    def use_lengths(self, anim: Optional['Animation']):
        """Usa le lunghezze delle ossa proprie di un'animazione."""
        own = anim.bone_lengths if anim is not None else {}
        for bone in self.bones.values():
            bone._own = own

    def use_scales(self, scales: Dict[str, float]):
        """Applica lo scorcio (1 = nessuno) alle ossa."""
        for bone in self.bones.values():
            bone.scale = scales.get(bone.name, 1.0)

    def get_scales(self) -> Dict[str, float]:
        """Scorcio attuale delle ossa, solo dove c'è."""
        return {n: b.scale for n, b in self.bones.items() if b.scale != 1.0}

    def resolve(self, origin_x: float = 0.0, origin_y: float = 0.0):
        """Compute world positions for all bones from root."""
        self.root.world_x = origin_x
        self.root.world_y = origin_y
        self.root.world_angle = self.root.angle
        self._resolve_recursive(self.root)

    def _resolve_recursive(self, bone: Bone):
        ex, ey = bone.endpoint()
        for child in bone.children:
            child.world_x = ex
            child.world_y = ey
            child.world_angle = bone.world_angle + child.angle
            self._resolve_recursive(child)

    def get_ordered_bones(self) -> List[Bone]:
        """Return all bones in depth-first order."""
        result = []
        self._dfs(self.root, result)
        return result

    def _dfs(self, bone: Bone, result: List[Bone]):
        result.append(bone)
        for child in bone.children:
            self._dfs(child, result)

    def get_depth(self, bone: Bone) -> int:
        d = 0
        b = bone
        while b.parent is not None:
            d += 1
            b = b.parent
        return d


class SkeletonPart:
    """A small sprite attached to a bone."""

    TRANSPARENT = 0xFF

    def __init__(self, name: str, bone_name: str = "root",
                 width: int = 8, height: int = 8):
        self.name = name
        self.bone_name = bone_name
        self.pixels = np.full((height, width), self.TRANSPARENT, dtype=np.uint8)
        self.anchor_x = width // 2
        self.anchor_y = height // 2
        # Second anchor (tip of bone). None = single-anchor mode (use bone angle)
        self.anchor2_x = None
        self.anchor2_y = None
        self.z_order = 0
        self.visible = True
        self.render_scale = 1  # 1=normal, 2=2x supersampling, 3=3x
        self.preserve_mask = np.zeros((height, width), dtype=np.bool_)

    def resize(self, new_w: int, new_h: int):
        old = self.pixels
        self.pixels = np.full((new_h, new_w), self.TRANSPARENT, dtype=np.uint8)
        ch = min(old.shape[0], new_h)
        cw = min(old.shape[1], new_w)
        self.pixels[:ch, :cw] = old[:ch, :cw]
        old_mask = self.preserve_mask
        self.preserve_mask = np.zeros((new_h, new_w), dtype=np.bool_)
        mh = min(old_mask.shape[0], new_h)
        mw = min(old_mask.shape[1], new_w)
        self.preserve_mask[:mh, :mw] = old_mask[:mh, :mw]
        self.anchor_x = min(self.anchor_x, new_w - 1)
        self.anchor_y = min(self.anchor_y, new_h - 1)


class PartBinding:
    """Binds a part to a specific bone within an animation."""

    def __init__(self, part_name: str, bone_name: str, flip_h: bool = False):
        self.part_name = part_name
        self.bone_name = bone_name
        self.flip_h = flip_h


class Keyframe:
    """Stores bone angles at a specific frame."""

    def __init__(self, frame_index: int = 0):
        self.frame_index = frame_index
        self.bone_angles: Dict[str, float] = {}  # bone_name -> angle
        self.bone_scales: Dict[str, float] = {}  # scorcio, solo se diverso da 1
        self.offset_x: float = 0.0  # per-keyframe origin offset
        self.offset_y: float = 0.0
        self.easing = 'linear'
        self.ghost_of: Optional[int] = None  # frame_index of source KF, or None
        self.ghost_swap: bool = False  # ghost con le ossa *_l e *_r scambiate

    def swap_scales(self):
        other = {'_l': '_r', '_r': '_l'}
        self.bone_scales = {(n[:-2] + other[n[-2:]] if n[-2:] in other else n): v
                            for n, v in self.bone_scales.items()}

    def swap_left_right(self):
        """Scambia rotazioni e scorcio delle ossa *_l con quelle *_r."""
        self.swap_scales()
        angles = self.bone_angles
        for left in [bn for bn in angles if bn.endswith('_l')]:
            right = left[:-2] + '_r'
            if right in angles:
                angles[left], angles[right] = angles[right], angles[left]


class Animation:
    """A named animation sequence with keyframes."""

    def __init__(self, name: str = "idle", total_frames: int = 4, fps: int = 8):
        self.name = name
        self.total_frames = total_frames
        self.fps = fps
        self.loop = True
        self.keyframes: List[Keyframe] = []
        self.part_bindings: Optional[List[PartBinding]] = None  # None = use all parts (legacy)
        self.bone_lengths: Dict[str, float] = {}  # ossa con lunghezza propria
        self.skip_last_kf = False  # skip last frame in loop if it has a keyframe
        self.flip_h = False  # mirror: flip rendered output horizontally
        # FOR-loop region: repeat a sub-range of frames
        self.loop_start: Optional[int] = None   # frame index (inclusive)
        self.loop_end: Optional[int] = None     # frame index (exclusive)
        self.loop_count: int = 1                 # total repetitions (1 = no repeat)

    def has_loop_region(self) -> bool:
        """Check if a valid loop region is defined."""
        return (self.loop_start is not None and self.loop_end is not None
                and self.loop_count > 1 and self.loop_end > self.loop_start)

    def get_effective_total_frames(self) -> int:
        """Total frames including loop repetitions."""
        if not self.has_loop_region():
            return self.total_frames
        loop_len = self.loop_end - self.loop_start
        extra = loop_len * (self.loop_count - 1)
        return self.total_frames + extra

    def map_effective_frame(self, eff_frame: int) -> int:
        """Map an effective (expanded) frame index to the base animation frame."""
        if not self.has_loop_region():
            return eff_frame
        ls, le = self.loop_start, self.loop_end
        loop_len = le - ls
        if eff_frame < ls:
            return eff_frame
        # Within the repeated region
        region_frame = eff_frame - ls
        total_loop_frames = loop_len * self.loop_count
        if region_frame < total_loop_frames:
            return ls + (region_frame % loop_len)
        # After the loop region
        return eff_frame - loop_len * (self.loop_count - 1)

    def add_keyframe(self, frame_index: int, bone_angles: Dict[str, float],
                     offset_x: float = 0.0, offset_y: float = 0.0,
                     bone_scales: Optional[Dict[str, float]] = None) -> Keyframe:
        # Preserve offset from existing keyframe at same index if not specified
        for old_kf in self.keyframes:
            if old_kf.frame_index == frame_index:
                if offset_x == 0.0 and offset_y == 0.0:
                    offset_x, offset_y = old_kf.offset_x, old_kf.offset_y
                break
        # Replace existing keyframe at same index
        self.keyframes = [kf for kf in self.keyframes if kf.frame_index != frame_index]
        kf = Keyframe(frame_index)
        kf.bone_angles = dict(bone_angles)
        kf.bone_scales = dict(bone_scales or {})
        kf.offset_x = offset_x
        kf.offset_y = offset_y
        self.keyframes.append(kf)
        self.keyframes.sort(key=lambda k: k.frame_index)
        return kf

    def remove_keyframe(self, frame_index: int) -> bool:
        before = len(self.keyframes)
        self.keyframes = [kf for kf in self.keyframes if kf.frame_index != frame_index]
        removed = len(self.keyframes) < before
        if removed:
            # Unlink any ghosts that referenced the removed KF
            for kf in self.keyframes:
                if kf.ghost_of == frame_index:
                    kf.ghost_of = None
        return removed

    def _find_surrounding(self, frame: float):
        """Find surrounding keyframes and interpolation t for a given frame."""
        if not self.keyframes:
            return None, None, 0.0
        if len(self.keyframes) == 1:
            return self.keyframes[0], self.keyframes[0], 0.0

        kf_before = self.keyframes[0]
        kf_after = self.keyframes[-1]
        for kf in self.keyframes:
            if kf.frame_index <= frame:
                kf_before = kf
            if kf.frame_index >= frame and kf is not kf_before:
                kf_after = kf
                break

        if kf_before is kf_after or kf_before.frame_index == kf_after.frame_index:
            return kf_before, kf_before, 0.0

        t = (frame - kf_before.frame_index) / (kf_after.frame_index - kf_before.frame_index)
        t = max(0.0, min(1.0, t))

        if kf_before.easing == 'ease_in':
            t = t * t
        elif kf_before.easing == 'ease_out':
            t = 1.0 - (1.0 - t) ** 2
        elif kf_before.easing == 'ease_in_out':
            t = 3 * t * t - 2 * t * t * t

        return kf_before, kf_after, t

    def _resolve_kf(self, kf: 'Keyframe') -> 'Keyframe':
        """Resolve ghost reference: return the source KF if ghost, else self.
        Con ghost_swap restituisce una copia della sorgente a lati scambiati."""
        if kf.ghost_of is not None:
            for src in self.keyframes:
                if src.frame_index == kf.ghost_of and src.ghost_of is None:
                    if not kf.ghost_swap:
                        return src
                    swapped = Keyframe(src.frame_index)
                    swapped.bone_angles = dict(src.bone_angles)
                    swapped.bone_scales = dict(src.bone_scales)
                    swapped.offset_x = src.offset_x
                    swapped.offset_y = src.offset_y
                    swapped.swap_left_right()
                    return swapped
        return kf

    def get_pose_at(self, frame: float) -> Dict[str, float]:
        """Interpolate bone angles at given frame."""
        kf_before, kf_after, t = self._find_surrounding(frame)
        if kf_before is None:
            return {}
        kf_before = self._resolve_kf(kf_before)
        kf_after = self._resolve_kf(kf_after)
        if kf_before is kf_after:
            return dict(kf_before.bone_angles)

        all_bones = set(kf_before.bone_angles.keys()) | set(kf_after.bone_angles.keys())
        result = {}
        for bone_name in all_bones:
            a = kf_before.bone_angles.get(bone_name, 0.0)
            b = kf_after.bone_angles.get(bone_name, 0.0)
            # Shortest arc interpolation
            diff = math.atan2(math.sin(b - a), math.cos(b - a))
            result[bone_name] = a + diff * t
        return result

    def get_scales_at(self, frame: float) -> Dict[str, float]:
        """Interpolate bone foreshortening at given frame."""
        kf_before, kf_after, t = self._find_surrounding(frame)
        if kf_before is None:
            return {}
        a = self._resolve_kf(kf_before).bone_scales
        b = self._resolve_kf(kf_after).bone_scales
        return {n: a.get(n, 1.0) + (b.get(n, 1.0) - a.get(n, 1.0)) * t
                for n in set(a) | set(b)}

    def get_offset_at(self, frame: float) -> Tuple[float, float]:
        """Interpolate origin offset at given frame."""
        kf_before, kf_after, t = self._find_surrounding(frame)
        if kf_before is None:
            return 0.0, 0.0
        kf_before = self._resolve_kf(kf_before)
        kf_after = self._resolve_kf(kf_after)
        if kf_before is kf_after:
            return kf_before.offset_x, kf_before.offset_y
        ox = kf_before.offset_x + (kf_after.offset_x - kf_before.offset_x) * t
        oy = kf_before.offset_y + (kf_after.offset_y - kf_before.offset_y) * t
        return ox, oy


class SkeletonProject:
    """Top-level container for all skeleton animation data."""

    def __init__(self):
        self.skeleton = Skeleton()
        self.parts: List[SkeletonPart] = []
        self.animations: List[Animation] = []
        self.origin_x = 16
        self.origin_y = 28
        self.sprite_w = 32
        self.sprite_h = 32
        self.current_off_x = 0.0  # runtime offset from animation keyframes
        self.current_off_y = 0.0

    def _find_part(self, name: str) -> Optional[SkeletonPart]:
        for p in self.parts:
            if p.name == name:
                return p
        return None

    def _get_render_list(self, bindings):
        """Return list of (part, bone_name, flip_h) sorted by z_order."""
        if bindings is not None:
            entries = []
            for b in bindings:
                part = self._find_part(b.part_name)
                if part and part.visible:
                    entries.append((part, b.bone_name, b.flip_h))
            entries.sort(key=lambda e: e[0].z_order)
            return entries
        # Legacy: all parts, default bone, no flip
        entries = []
        for part in self.parts:
            if part.visible:
                entries.append((part, part.bone_name, False))
        entries.sort(key=lambda e: e[0].z_order)
        return entries

    def render_frame(self, animation_idx: int, frame: float,
                     palette_colors: list = None) -> np.ndarray:
        """Composite all parts for a given animation frame.
        Returns a (sprite_h, sprite_w) uint8 array of palette indices."""
        output = np.full((self.sprite_h, self.sprite_w), SkeletonPart.TRANSPARENT,
                         dtype=np.uint8)

        # Get pose and offset
        off_x, off_y = 0.0, 0.0
        bindings = None
        anim_flip_h = False
        if 0 <= animation_idx < len(self.animations):
            anim = self.animations[animation_idx]
            pose = anim.get_pose_at(frame)
            off_x, off_y = anim.get_offset_at(frame)
            bindings = anim.part_bindings
            anim_flip_h = anim.flip_h
            self.skeleton.use_lengths(anim)
            self.skeleton.use_scales(anim.get_scales_at(frame))
        else:
            pose = {}
            self.skeleton.use_lengths(None)
            self.skeleton.use_scales({})

        # Apply pose to skeleton
        for bone_name, angle in pose.items():
            if bone_name in self.skeleton.bones:
                self.skeleton.bones[bone_name].angle = angle
        # Reset root angle if not in pose (old keyframes without root)
        if "root" not in pose:
            self.skeleton.root.angle = 0.0

        self.skeleton.resolve(self.origin_x + off_x, self.origin_y + off_y)

        for part, bone_name, flip_h in self._get_render_list(bindings):
            if bone_name not in self.skeleton.bones:
                continue
            bone = self.skeleton.bones[bone_name]
            self._blit_rotated_part(output, part, bone, palette_colors, flip_h)

        if anim_flip_h:
            output = np.ascontiguousarray(output[:, ::-1])

        return output

    def render_current_pose(self, palette_colors: list = None,
                            bindings=None, flip_h: bool = False) -> np.ndarray:
        """Composite all parts using current bone angles (no animation pose applied).
        Returns a (sprite_h, sprite_w) uint8 array of palette indices.
        If bindings is provided, only render bound parts.
        If flip_h is True, flip the output horizontally."""
        output = np.full((self.sprite_h, self.sprite_w), SkeletonPart.TRANSPARENT,
                         dtype=np.uint8)
        self.skeleton.resolve(self.origin_x + self.current_off_x,
                              self.origin_y + self.current_off_y)
        for part, bone_name, part_flip in self._get_render_list(bindings):
            if bone_name not in self.skeleton.bones:
                continue
            bone = self.skeleton.bones[bone_name]
            self._blit_rotated_part(output, part, bone, palette_colors, part_flip)
        if flip_h:
            output = np.ascontiguousarray(output[:, ::-1])
        return output

    def _blit_rotated_part(self, output: np.ndarray, part: SkeletonPart, bone: Bone,
                           palette_colors: list = None, flip_h: bool = False):
        """Blit a part rotated by bone's world_angle onto output.
        With 2-point anchoring: anchor1 maps to bone base, rotation aligns
        anchor1->anchor2 vector with the bone direction.
        Supports render_scale > 1: averages sub-pixel RGB and finds nearest palette color.
        If flip_h, the part is mirrored horizontally before rotation."""
        scale = max(1, part.render_scale)
        ph, pw = part.pixels.shape
        ax = part.anchor_x / scale
        ay = part.anchor_y / scale
        if flip_h:
            ax = pw / scale - ax
        bx, by = bone.world_x, bone.world_y

        if part.anchor2_x is not None and part.anchor2_y is not None:
            dx_a = part.anchor2_x / scale - ax
            dy_a = part.anchor2_y / scale - ay
            part_angle = math.atan2(dy_a, dx_a)
            angle = bone.world_angle - part_angle
        else:
            angle = bone.world_angle

        cos_a = math.cos(-angle)
        sin_a = math.sin(-angle)
        oh, ow = output.shape

        ew = pw / scale
        eh = ph / scale

        corners = [(-ax, -ay), (ew - ax, -ay), (ew - ax, eh - ay), (-ax, eh - ay)]
        rot_corners = [(math.cos(angle) * cx - math.sin(angle) * cy,
                        math.sin(angle) * cx + math.cos(angle) * cy)
                       for cx, cy in corners]
        # Scorcio: la parte si schiaccia lungo la direzione dell'osso
        ux, uy = math.cos(bone.world_angle), math.sin(bone.world_angle)
        grow = bone.scale - 1.0
        stretch = 1.0 / bone.scale - 1.0
        rot_corners = [(cx + ux * (cx * ux + cy * uy) * grow,
                        cy + uy * (cx * ux + cy * uy) * grow)
                       for cx, cy in rot_corners]
        min_rx = min(c[0] for c in rot_corners)
        max_rx = max(c[0] for c in rot_corners)
        min_ry = min(c[1] for c in rot_corners)
        max_ry = max(c[1] for c in rot_corners)

        if scale == 1:
            for out_x in range(int(bx + min_rx) - 1, int(bx + max_rx) + 2):
                for out_y in range(int(by + min_ry) - 1, int(by + max_ry) + 2):
                    if not (0 <= out_x < ow and 0 <= out_y < oh):
                        continue
                    dx = out_x - bx
                    dy = out_y - by
                    along = (dx * ux + dy * uy) * stretch
                    dx += ux * along
                    dy += uy * along
                    sx = cos_a * dx - sin_a * dy + ax
                    sy = sin_a * dx + cos_a * dy + ay
                    ix = int(round(sx))
                    iy = int(round(sy))
                    if flip_h:
                        ix = pw - 1 - ix
                    if 0 <= ix < pw and 0 <= iy < ph:
                        c = part.pixels[iy, ix]
                        if c != SkeletonPart.TRANSPARENT:
                            output[out_y, out_x] = c
        else:
            # Build palette LUT for nearest-color search (once per part)
            use_rgb = palette_colors is not None and len(palette_colors) > 0
            if use_rgb:
                pal_arr = self._get_palette_array(palette_colors)

            pmask = part.preserve_mask

            for out_x in range(int(bx + min_rx) - 1, int(bx + max_rx) + 2):
                for out_y in range(int(by + min_ry) - 1, int(by + max_ry) + 2):
                    if not (0 <= out_x < ow and 0 <= out_y < oh):
                        continue
                    # Sample sub-pixels
                    r_sum, g_sum, b_sum = 0, 0, 0
                    n_opaque = 0
                    preserved_color = -1
                    for si in range(scale):
                        for sj in range(scale):
                            sub_x = out_x - 0.5 + (si + 0.5) / scale
                            sub_y = out_y - 0.5 + (sj + 0.5) / scale
                            dx = sub_x - bx
                            dy = sub_y - by
                            along = (dx * ux + dy * uy) * stretch
                            dx += ux * along
                            dy += uy * along
                            wx = cos_a * dx - sin_a * dy + ax
                            wy = sin_a * dx + cos_a * dy + ay
                            ipx = int(wx * scale)
                            ipy = int(wy * scale)
                            if flip_h:
                                ipx = pw - 1 - ipx
                            if 0 <= ipx < pw and 0 <= ipy < ph:
                                c = part.pixels[ipy, ipx]
                                if c != SkeletonPart.TRANSPARENT:
                                    n_opaque += 1
                                    if preserved_color < 0 and pmask[ipy, ipx]:
                                        preserved_color = c
                                    if use_rgb and c < len(palette_colors):
                                        r_sum += pal_arr[c, 0]
                                        g_sum += pal_arr[c, 1]
                                        b_sum += pal_arr[c, 2]

                    # Need at least half the samples to be opaque
                    if n_opaque >= (scale * scale + 1) // 2:
                        if preserved_color >= 0:
                            output[out_y, out_x] = preserved_color
                        elif use_rgb:
                            avg_r = r_sum / n_opaque
                            avg_g = g_sum / n_opaque
                            avg_b = b_sum / n_opaque
                            output[out_y, out_x] = self._nearest_color(
                                avg_r, avg_g, avg_b, pal_arr)
                        else:
                            # Fallback: just pick center sample
                            cx = out_x - bx
                            cy = out_y - by
                            along = (cx * ux + cy * uy) * stretch
                            cx += ux * along
                            cy += uy * along
                            sx = cos_a * cx - sin_a * cy + ax
                            sy = sin_a * cx + cos_a * cy + ay
                            ix = int(round(sx * scale))
                            iy = int(round(sy * scale))
                            if flip_h:
                                ix = pw - 1 - ix
                            if 0 <= ix < pw and 0 <= iy < ph:
                                c = part.pixels[iy, ix]
                                if c != SkeletonPart.TRANSPARENT:
                                    output[out_y, out_x] = c

    def _get_palette_array(self, palette_colors: list) -> np.ndarray:
        """Convert palette color list to Nx3 numpy array (cached)."""
        pal_id = id(palette_colors)
        if hasattr(self, '_pal_cache_id') and self._pal_cache_id == pal_id:
            return self._pal_cache_arr
        arr = np.zeros((len(palette_colors), 3), dtype=np.float32)
        for i, c in enumerate(palette_colors):
            arr[i, 0] = c[0]
            arr[i, 1] = c[1]
            arr[i, 2] = c[2]
        self._pal_cache_id = pal_id
        self._pal_cache_arr = arr
        return arr

    @staticmethod
    def _nearest_color(r: float, g: float, b: float, pal_arr: np.ndarray) -> int:
        """Find palette index closest to (r,g,b) using squared Euclidean distance."""
        diff = pal_arr - np.array([r, g, b], dtype=np.float32)
        dist = np.sum(diff * diff, axis=1)
        return int(np.argmin(dist))

    @staticmethod
    def create_humanoid() -> 'SkeletonProject':
        """Create a default humanoid skeleton project."""
        proj = SkeletonProject()
        sk = proj.skeleton
        sk.name = "humanoid"
        PI = math.pi
        # Spine (going up: angle = -PI/2)
        sk.add_bone("hip", "root", length=4, angle=-PI/2, order=3)
        sk.add_bone("torso", "hip", length=6, angle=0, order=3)
        sk.add_bone("neck", "torso", length=2, angle=0, order=5)
        sk.add_bone("head", "neck", length=4, angle=0, order=5)
        # Arms
        sk.add_bone("shoulder_r", "torso", length=1, angle=PI/2 + 0.3, order=2)
        sk.add_bone("arm_r", "shoulder_r", length=5, angle=0.5, order=2)
        sk.add_bone("forearm_r", "arm_r", length=4, angle=0.3, order=2)
        sk.add_bone("shoulder_l", "torso", length=1, angle=PI/2 - 0.3, order=4)
        sk.add_bone("arm_l", "shoulder_l", length=5, angle=-0.5, order=4)
        sk.add_bone("forearm_l", "arm_l", length=4, angle=-0.3, order=4)
        # Legs
        sk.add_bone("thigh_r", "root", length=6, angle=PI/2 + 0.15, order=2)
        sk.add_bone("shin_r", "thigh_r", length=6, angle=-0.15, order=2)
        sk.add_bone("thigh_l", "root", length=6, angle=PI/2 - 0.15, order=4)
        sk.add_bone("shin_l", "thigh_l", length=6, angle=0.15, order=4)

        # Default idle animation
        idle = Animation("idle", total_frames=1, fps=1)
        idle.add_keyframe(0, {})
        proj.animations.append(idle)

        return proj
