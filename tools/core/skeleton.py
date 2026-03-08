"""Skeleton animation data structures: bones, parts, keyframes, animations."""

import math
import numpy as np
from typing import Optional, Dict, List, Tuple


class Bone:
    """A single bone in the skeleton tree."""

    def __init__(self, name: str, length: float = 10.0, angle: float = 0.0,
                 order: int = 0, parent: Optional['Bone'] = None):
        self.name = name
        self.length = length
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
        return (self.world_x + math.cos(self.world_angle) * self.length,
                self.world_y + math.sin(self.world_angle) * self.length)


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
        self.z_order = 0
        self.visible = True

    def resize(self, new_w: int, new_h: int):
        old = self.pixels
        self.pixels = np.full((new_h, new_w), self.TRANSPARENT, dtype=np.uint8)
        ch = min(old.shape[0], new_h)
        cw = min(old.shape[1], new_w)
        self.pixels[:ch, :cw] = old[:ch, :cw]
        self.anchor_x = min(self.anchor_x, new_w - 1)
        self.anchor_y = min(self.anchor_y, new_h - 1)


class Keyframe:
    """Stores bone angles at a specific frame."""

    def __init__(self, frame_index: int = 0):
        self.frame_index = frame_index
        self.bone_angles: Dict[str, float] = {}  # bone_name -> angle
        self.easing = 'linear'


class Animation:
    """A named animation sequence with keyframes."""

    def __init__(self, name: str = "idle", total_frames: int = 4, fps: int = 8):
        self.name = name
        self.total_frames = total_frames
        self.fps = fps
        self.loop = True
        self.keyframes: List[Keyframe] = []

    def add_keyframe(self, frame_index: int, bone_angles: Dict[str, float]) -> Keyframe:
        # Replace existing keyframe at same index
        self.keyframes = [kf for kf in self.keyframes if kf.frame_index != frame_index]
        kf = Keyframe(frame_index)
        kf.bone_angles = dict(bone_angles)
        self.keyframes.append(kf)
        self.keyframes.sort(key=lambda k: k.frame_index)
        return kf

    def remove_keyframe(self, frame_index: int) -> bool:
        before = len(self.keyframes)
        self.keyframes = [kf for kf in self.keyframes if kf.frame_index != frame_index]
        return len(self.keyframes) < before

    def get_pose_at(self, frame: float) -> Dict[str, float]:
        """Interpolate bone angles at given frame."""
        if not self.keyframes:
            return {}
        if len(self.keyframes) == 1:
            return dict(self.keyframes[0].bone_angles)

        # Find surrounding keyframes
        kf_before = self.keyframes[0]
        kf_after = self.keyframes[-1]
        for kf in self.keyframes:
            if kf.frame_index <= frame:
                kf_before = kf
            if kf.frame_index >= frame and kf is not kf_before:
                kf_after = kf
                break

        if kf_before is kf_after or kf_before.frame_index == kf_after.frame_index:
            return dict(kf_before.bone_angles)

        # Interpolate
        t = (frame - kf_before.frame_index) / (kf_after.frame_index - kf_before.frame_index)
        t = max(0.0, min(1.0, t))

        # Apply easing
        if kf_before.easing == 'ease_in':
            t = t * t
        elif kf_before.easing == 'ease_out':
            t = 1.0 - (1.0 - t) ** 2
        elif kf_before.easing == 'ease_in_out':
            t = 3 * t * t - 2 * t * t * t

        all_bones = set(kf_before.bone_angles.keys()) | set(kf_after.bone_angles.keys())
        result = {}
        for bone_name in all_bones:
            a = kf_before.bone_angles.get(bone_name, 0.0)
            b = kf_after.bone_angles.get(bone_name, 0.0)
            # Shortest arc interpolation
            diff = math.atan2(math.sin(b - a), math.cos(b - a))
            result[bone_name] = a + diff * t
        return result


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

    def render_frame(self, animation_idx: int, frame: float,
                     palette_colors: list = None) -> np.ndarray:
        """Composite all parts for a given animation frame.
        Returns a (sprite_h, sprite_w) uint8 array of palette indices."""
        output = np.full((self.sprite_h, self.sprite_w), SkeletonPart.TRANSPARENT,
                         dtype=np.uint8)

        # Get pose
        if 0 <= animation_idx < len(self.animations):
            anim = self.animations[animation_idx]
            pose = anim.get_pose_at(frame)
        else:
            pose = {}

        # Apply pose to skeleton
        for bone_name, angle in pose.items():
            if bone_name in self.skeleton.bones:
                self.skeleton.bones[bone_name].angle = angle

        self.skeleton.resolve(self.origin_x, self.origin_y)

        # Sort parts by z_order
        sorted_parts = sorted(self.parts, key=lambda p: p.z_order)

        for part in sorted_parts:
            if not part.visible:
                continue
            if part.bone_name not in self.skeleton.bones:
                continue
            bone = self.skeleton.bones[part.bone_name]
            self._blit_rotated_part(output, part, bone)

        return output

    def _blit_rotated_part(self, output: np.ndarray, part: SkeletonPart, bone: Bone):
        """Blit a part rotated by bone's world_angle onto output."""
        ph, pw = part.pixels.shape
        angle = bone.world_angle
        cos_a = math.cos(-angle)
        sin_a = math.sin(-angle)
        ax, ay = part.anchor_x, part.anchor_y
        bx, by = bone.world_x, bone.world_y
        oh, ow = output.shape

        # Compute bounding box of rotated part in world coords
        corners = [(-ax, -ay), (pw - ax, -ay), (pw - ax, ph - ay), (-ax, ph - ay)]
        rot_corners = [(math.cos(angle) * cx - math.sin(angle) * cy,
                        math.sin(angle) * cx + math.cos(angle) * cy)
                       for cx, cy in corners]
        min_rx = min(c[0] for c in rot_corners)
        max_rx = max(c[0] for c in rot_corners)
        min_ry = min(c[1] for c in rot_corners)
        max_ry = max(c[1] for c in rot_corners)

        # Scan output pixels (x = column, y = row)
        for out_x in range(int(bx + min_rx) - 1, int(bx + max_rx) + 2):
            for out_y in range(int(by + min_ry) - 1, int(by + max_ry) + 2):
                if not (0 <= out_x < ow and 0 <= out_y < oh):
                    continue
                # Inverse rotate to find source pixel
                dx = out_x - bx
                dy = out_y - by
                sx = cos_a * dx - sin_a * dy + ax
                sy = sin_a * dx + cos_a * dy + ay
                ix = int(round(sx))
                iy = int(round(sy))
                if 0 <= ix < pw and 0 <= iy < ph:
                    c = part.pixels[iy, ix]
                    if c != SkeletonPart.TRANSPARENT:
                        output[out_y, out_x] = c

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
