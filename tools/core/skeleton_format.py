"""Save/load skeleton projects as JSON .skel files."""

import json
import base64
import numpy as np
from typing import Optional
from .skeleton import Bone, Skeleton, SkeletonPart, PartBinding, Keyframe, Animation, SkeletonProject


class SkeletonFormat:
    EXTENSION = '.skel'

    @staticmethod
    def save(filepath: str, project: SkeletonProject) -> bool:
        try:
            data = {
                'version': 1,
                'sprite_size': [project.sprite_w, project.sprite_h],
                'origin': [project.origin_x, project.origin_y],
                'skeleton': SkeletonFormat._serialize_skeleton(project.skeleton),
                'parts': [SkeletonFormat._serialize_part(p) for p in project.parts],
                'animations': [SkeletonFormat._serialize_animation(a) for a in project.animations],
            }
            with open(filepath, 'w') as f:
                json.dump(data, f, indent=2)
            return True
        except Exception as e:
            print(f"Error saving skeleton: {e}")
            return False

    @staticmethod
    def load(filepath: str) -> Optional[SkeletonProject]:
        try:
            with open(filepath, 'r') as f:
                data = json.load(f)
            proj = SkeletonProject()
            proj.sprite_w, proj.sprite_h = data.get('sprite_size', [32, 32])
            proj.origin_x, proj.origin_y = data.get('origin', [16, 28])
            proj.skeleton = SkeletonFormat._deserialize_skeleton(data.get('skeleton', {}))
            proj.parts = [SkeletonFormat._deserialize_part(p) for p in data.get('parts', [])]
            proj.animations = [SkeletonFormat._deserialize_animation(a) for a in data.get('animations', [])]
            return proj
        except Exception as e:
            print(f"Error loading skeleton: {e}")
            return None

    # -- Serialization helpers --

    @staticmethod
    def _serialize_skeleton(sk: Skeleton) -> dict:
        bones = []
        for bone in sk.get_ordered_bones():
            bones.append({
                'name': bone.name,
                'parent': bone.parent.name if bone.parent else None,
                'length': bone.base_length,
                'angle': bone.angle,
                'order': bone.order,
            })
        return {'name': sk.name, 'bones': bones}

    @staticmethod
    def _deserialize_skeleton(data: dict) -> Skeleton:
        sk = Skeleton(data.get('name', 'skeleton'))
        bones_data = data.get('bones', [])
        if not bones_data:
            return sk
        # First entry should be root
        root_data = bones_data[0]
        sk.root.length = root_data.get('length', 0)
        sk.root.angle = root_data.get('angle', 0)
        sk.root.order = root_data.get('order', 0)
        for bd in bones_data[1:]:
            sk.add_bone(
                bd['name'],
                bd.get('parent', 'root'),
                bd.get('length', 10),
                bd.get('angle', 0),
                bd.get('order', 0),
            )
        return sk

    @staticmethod
    def _serialize_part(part: SkeletonPart) -> dict:
        h, w = part.pixels.shape
        raw = part.pixels.tobytes()
        d = {
            'name': part.name,
            'bone': part.bone_name,
            'size': [w, h],
            'anchor': [part.anchor_x, part.anchor_y],
            'z_order': part.z_order,
            'visible': part.visible,
            'pixels_b64': base64.b64encode(raw).decode('ascii'),
        }
        if part.anchor2_x is not None and part.anchor2_y is not None:
            d['anchor2'] = [part.anchor2_x, part.anchor2_y]
        if part.render_scale > 1:
            d['render_scale'] = part.render_scale
        if np.any(part.preserve_mask):
            d['preserve_b64'] = base64.b64encode(
                part.preserve_mask.astype(np.uint8).tobytes()).decode('ascii')
        return d

    @staticmethod
    def _deserialize_part(data: dict) -> SkeletonPart:
        w, h = data.get('size', [8, 8])
        part = SkeletonPart(data['name'], data.get('bone', 'root'), w, h)
        part.anchor_x, part.anchor_y = data.get('anchor', [w // 2, h // 2])
        if 'anchor2' in data:
            part.anchor2_x, part.anchor2_y = data['anchor2']
        part.z_order = data.get('z_order', 0)
        part.visible = data.get('visible', True)
        part.render_scale = data.get('render_scale', 1)
        b64 = data.get('pixels_b64', '')
        if b64:
            raw = base64.b64decode(b64)
            part.pixels = np.frombuffer(raw, dtype=np.uint8).reshape((h, w)).copy()
        p_b64 = data.get('preserve_b64', '')
        if p_b64:
            raw = base64.b64decode(p_b64)
            part.preserve_mask = np.frombuffer(raw, dtype=np.uint8).reshape((h, w)).astype(np.bool_).copy()
        return part

    @staticmethod
    def _serialize_animation(anim: Animation) -> dict:
        d = {
            'name': anim.name,
            'total_frames': anim.total_frames,
            'fps': anim.fps,
            'loop': anim.loop,
            'skip_last_kf': anim.skip_last_kf,
            'flip_h': anim.flip_h,
            **({'bone_lengths': dict(anim.bone_lengths)} if anim.bone_lengths else {}),
            **(({'loop_start': anim.loop_start, 'loop_end': anim.loop_end,
                 'loop_count': anim.loop_count} if anim.has_loop_region() else {})),
            'keyframes': [
                {
                    'frame': kf.frame_index,
                    'angles': kf.bone_angles,
                    **({'scales': dict(kf.bone_scales)} if kf.bone_scales else {}),
                    'easing': kf.easing,
                    'offset': [kf.offset_x, kf.offset_y],
                    **(({'ghost_of': kf.ghost_of} if kf.ghost_of is not None else {})),
                    **({'ghost_swap': True} if kf.ghost_of is not None and kf.ghost_swap else {}),
                }
                for kf in anim.keyframes
            ],
        }
        if anim.part_bindings is not None:
            d['part_bindings'] = [
                {
                    'part': b.part_name,
                    'bone': b.bone_name,
                    'flip_h': b.flip_h,
                }
                for b in anim.part_bindings
            ]
        return d

    @staticmethod
    def _deserialize_animation(data: dict) -> Animation:
        anim = Animation(
            data.get('name', 'anim'),
            data.get('total_frames', 4),
            data.get('fps', 8),
        )
        anim.loop = data.get('loop', True)
        anim.skip_last_kf = data.get('skip_last_kf', False)
        anim.flip_h = data.get('flip_h', False)
        anim.bone_lengths = {k: float(v) for k, v in data.get('bone_lengths', {}).items()}
        anim.loop_start = data.get('loop_start', None)
        anim.loop_end = data.get('loop_end', None)
        anim.loop_count = data.get('loop_count', 1)
        for kfd in data.get('keyframes', []):
            kf = Keyframe(kfd.get('frame', 0))
            kf.bone_angles = {k: float(v) for k, v in kfd.get('angles', {}).items()}
            kf.bone_scales = {k: float(v) for k, v in kfd.get('scales', {}).items()}
            kf.easing = kfd.get('easing', 'linear')
            off = kfd.get('offset', [0, 0])
            kf.offset_x, kf.offset_y = float(off[0]), float(off[1])
            kf.ghost_of = kfd.get('ghost_of', None)
            kf.ghost_swap = kfd.get('ghost_swap', False)
            anim.keyframes.append(kf)
        anim.keyframes.sort(key=lambda k: k.frame_index)
        if 'part_bindings' in data:
            anim.part_bindings = [
                PartBinding(
                    bd.get('part', ''),
                    bd.get('bone', 'root'),
                    bd.get('flip_h', False),
                )
                for bd in data['part_bindings']
            ]
        return anim
