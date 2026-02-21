"""File format handlers for .raw, .map, and .fnt files"""

import struct
import numpy as np
from collections import OrderedDict
from typing import Optional, Dict, List, Tuple


class RawSpriteFormat:
    """Handler for 32x32 sprite .raw files (1024 bytes)"""

    WIDTH = 32
    HEIGHT = 32
    SIZE = WIDTH * HEIGHT  # 1024 bytes

    @staticmethod
    def load(filepath: str) -> Optional[np.ndarray]:
        """
        Load 32x32 sprite from .raw file

        Args:
            filepath: Path to .raw sprite file

        Returns:
            numpy array (32, 32) of uint8 or None if error
        """
        try:
            with open(filepath, 'rb') as f:
                data = f.read(RawSpriteFormat.SIZE)

            if len(data) != RawSpriteFormat.SIZE:
                print(f"Error: Expected {RawSpriteFormat.SIZE} bytes, got {len(data)}")
                return None

            # Reshape to 32x32
            sprite = np.frombuffer(data, dtype=np.uint8).reshape((RawSpriteFormat.HEIGHT, RawSpriteFormat.WIDTH))
            print(f"✓ Sprite loaded: {filepath}")
            return sprite

        except Exception as e:
            print(f"Error loading sprite: {e}")
            return None

    @staticmethod
    def save(filepath: str, data: np.ndarray) -> bool:
        """
        Save 32x32 sprite to .raw file

        Args:
            filepath: Path to output .raw file
            data: numpy array (32, 32) of uint8

        Returns:
            True if successful
        """
        try:
            if data.shape != (RawSpriteFormat.HEIGHT, RawSpriteFormat.WIDTH):
                print(f"Error: Expected shape {(RawSpriteFormat.HEIGHT, RawSpriteFormat.WIDTH)}, got {data.shape}")
                return False

            with open(filepath, 'wb') as f:
                f.write(data.astype(np.uint8).tobytes())

            print(f"✓ Sprite saved: {filepath}")
            return True

        except Exception as e:
            print(f"Error saving sprite: {e}")
            return False


class SpriteFormat:
    """Handler for .spr sprite files (SPRT header + concatenated frames)"""

    MAGIC = b"SPRT"
    VERSION = 1
    HEADER_SIZE = 16
    SPRITE_W = 32
    SPRITE_H = 32
    FRAME_SIZE = SPRITE_W * SPRITE_H  # 1024

    @staticmethod
    def load(filepath: str) -> Optional[Dict]:
        """
        Load .spr file

        Returns:
            Dict with width, height, frame_count, fps, flags, frames (list of ndarray)
            or None on error
        """
        try:
            with open(filepath, 'rb') as f:
                header = f.read(SpriteFormat.HEADER_SIZE)
                if len(header) < SpriteFormat.HEADER_SIZE:
                    print(f"Error: File too small for header")
                    return None

                magic = header[0:4]
                if magic != SpriteFormat.MAGIC:
                    print(f"Error: Invalid magic {magic}")
                    return None

                version, width, height, frame_count, fps, flags = struct.unpack(
                    '<HHHHHH', header[4:16]
                )

                if version != SpriteFormat.VERSION:
                    print(f"Error: Unsupported version {version}")
                    return None

                frame_size = width * height
                frames = []
                for i in range(frame_count):
                    data = f.read(frame_size)
                    if len(data) != frame_size:
                        print(f"Error: Not enough data for frame {i}")
                        return None
                    frame = np.frombuffer(data, dtype=np.uint8).reshape((height, width))
                    frames.append(frame.copy())

            print(f"✓ Sprite loaded: {filepath} ({frame_count} frames, {fps} fps)")
            return {
                'width': width,
                'height': height,
                'frame_count': frame_count,
                'fps': fps,
                'flags': flags,
                'frames': frames,
            }

        except Exception as e:
            print(f"Error loading sprite: {e}")
            return None

    @staticmethod
    def save(filepath: str, frames: List[np.ndarray], fps: int = 10, flags: int = 0) -> bool:
        """
        Save .spr file

        Args:
            filepath: Output path
            frames: List of (32, 32) uint8 arrays
            fps: Animation speed
            flags: Reserved
        """
        try:
            if not frames:
                print("Error: No frames to save")
                return False

            height, width = frames[0].shape

            with open(filepath, 'wb') as f:
                # Header
                f.write(SpriteFormat.MAGIC)
                f.write(struct.pack('<HHHHHH',
                    SpriteFormat.VERSION,
                    width, height,
                    len(frames),
                    fps, flags
                ))
                # Frame data
                for frame in frames:
                    f.write(frame.astype(np.uint8).tobytes())

            print(f"✓ Sprite saved: {filepath} ({len(frames)} frames)")
            return True

        except Exception as e:
            print(f"Error saving sprite: {e}")
            return False


class RawTilesetFormat:
    """Handler for 256x256 tileset .raw files (65536 bytes)"""

    WIDTH = 256
    HEIGHT = 256
    SIZE = WIDTH * HEIGHT  # 65536 bytes

    TILE_SIZE = 16
    TILES_PER_ROW = WIDTH // TILE_SIZE  # 16
    TOTAL_TILES = (WIDTH // TILE_SIZE) * (HEIGHT // TILE_SIZE)  # 256

    @staticmethod
    def load(filepath: str) -> Optional[np.ndarray]:
        """
        Load 256x256 tileset from .raw file

        Args:
            filepath: Path to .raw tileset file

        Returns:
            numpy array (256, 256) of uint8 or None if error
        """
        try:
            with open(filepath, 'rb') as f:
                data = f.read(RawTilesetFormat.SIZE)

            if len(data) != RawTilesetFormat.SIZE:
                print(f"Error: Expected {RawTilesetFormat.SIZE} bytes, got {len(data)}")
                return None

            # Reshape to 256x256
            tileset = np.frombuffer(data, dtype=np.uint8).reshape((RawTilesetFormat.HEIGHT, RawTilesetFormat.WIDTH))
            print(f"✓ Tileset loaded: {filepath}")
            return tileset

        except Exception as e:
            print(f"Error loading tileset: {e}")
            return None

    @staticmethod
    def save(filepath: str, data: np.ndarray) -> bool:
        """
        Save 256x256 tileset to .raw file

        Args:
            filepath: Path to output .raw file
            data: numpy array (256, 256) of uint8

        Returns:
            True if successful
        """
        try:
            if data.shape != (RawTilesetFormat.HEIGHT, RawTilesetFormat.WIDTH):
                print(f"Error: Expected shape {(RawTilesetFormat.HEIGHT, RawTilesetFormat.WIDTH)}, got {data.shape}")
                return False

            with open(filepath, 'wb') as f:
                f.write(data.astype(np.uint8).tobytes())

            print(f"✓ Tileset saved: {filepath}")
            return True

        except Exception as e:
            print(f"Error saving tileset: {e}")
            return False

    @staticmethod
    def get_tile(data: np.ndarray, tile_id: int) -> Optional[np.ndarray]:
        """
        Extract 16x16 tile from tileset

        Args:
            data: tileset array (256, 256)
            tile_id: tile index (0-255)

        Returns:
            16x16 numpy array or None
        """
        tile_id = int(tile_id)  # avoid numpy uint8 overflow in arithmetic
        if not (0 <= tile_id < RawTilesetFormat.TOTAL_TILES):
            return None

        tile_x = (tile_id % RawTilesetFormat.TILES_PER_ROW) * RawTilesetFormat.TILE_SIZE
        tile_y = (tile_id // RawTilesetFormat.TILES_PER_ROW) * RawTilesetFormat.TILE_SIZE

        return data[tile_y:tile_y + RawTilesetFormat.TILE_SIZE,
                    tile_x:tile_x + RawTilesetFormat.TILE_SIZE].copy()

    @staticmethod
    def set_tile(data: np.ndarray, tile_id: int, tile: np.ndarray) -> bool:
        """
        Set 16x16 tile in tileset

        Args:
            data: tileset array (256, 256)
            tile_id: tile index (0-255)
            tile: 16x16 numpy array

        Returns:
            True if successful
        """
        tile_id = int(tile_id)  # avoid numpy uint8 overflow in arithmetic
        if not (0 <= tile_id < RawTilesetFormat.TOTAL_TILES):
            return False

        if tile.shape != (RawTilesetFormat.TILE_SIZE, RawTilesetFormat.TILE_SIZE):
            return False

        tile_x = (tile_id % RawTilesetFormat.TILES_PER_ROW) * RawTilesetFormat.TILE_SIZE
        tile_y = (tile_id // RawTilesetFormat.TILES_PER_ROW) * RawTilesetFormat.TILE_SIZE

        data[tile_y:tile_y + RawTilesetFormat.TILE_SIZE,
             tile_x:tile_x + RawTilesetFormat.TILE_SIZE] = tile.astype(np.uint8)
        return True


class TilemapFormat:
    """Handler for TMAP tilemap files (v1, v2, v3)

    v2 adds an objects section after layer data.
    v3 adds per-cell group_ids on layer 0 (between L0 attrs and L1 data):
      Layout v3: Header(16) → L0 tile_ids(W*H) → L0 attrs(W*H) → L0 group_ids(W*H)
                 → L1 tile_ids(W*H) → L1 attrs(W*H) → obj_count(2) → objects(14*N)
    """

    MAGIC = b"TMAP"
    VERSION = 3
    TILE_SIZE = 16
    OBJECT_SIZE = 14  # bytes per object entry

    @staticmethod
    def load(filepath: str) -> Optional[Dict]:
        try:
            with open(filepath, 'rb') as f:
                header_data = f.read(16)
                if len(header_data) < 16:
                    print(f"Error: File too small for header")
                    return None

                magic = header_data[0:4]
                version, width, height, tile_size, layer_count, reserved = struct.unpack(
                    '<HHHHHH', header_data[4:16]
                )

                if magic != TilemapFormat.MAGIC:
                    print(f"Error: Invalid magic number {magic}")
                    return None

                if version not in (1, 2, 3):
                    print(f"Error: Unsupported version {version}")
                    return None

                map_size = width * height

                # Read layers
                layers = []
                for layer_idx in range(layer_count):
                    tile_ids_data = f.read(map_size)
                    if len(tile_ids_data) != map_size:
                        print(f"Error: Not enough data for layer {layer_idx} tile_ids")
                        return None
                    tile_ids = np.frombuffer(tile_ids_data, dtype=np.uint8).reshape((height, width))

                    attr_data = f.read(map_size)
                    if len(attr_data) != map_size:
                        print(f"Error: Not enough data for layer {layer_idx} attributes")
                        return None
                    attributes = np.frombuffer(attr_data, dtype=np.uint8).reshape((height, width))

                    layer_dict = {
                        'tile_ids': tile_ids,
                        'attributes': attributes
                    }

                    # v3: read group_ids after layer 0's tile_ids+attributes
                    if version >= 3 and layer_idx == 0:
                        group_data = f.read(map_size)
                        if len(group_data) != map_size:
                            print(f"Error: Not enough data for layer 0 group_ids")
                            return None
                        layer_dict['group_ids'] = np.frombuffer(group_data, dtype=np.uint8).reshape((height, width))
                    else:
                        layer_dict['group_ids'] = np.zeros((height, width), dtype=np.uint8)

                    layers.append(layer_dict)

                # Read objects (v2+ only)
                objects = []
                if version >= 2:
                    count_data = f.read(2)
                    if len(count_data) == 2:
                        object_count = struct.unpack('<H', count_data)[0]
                        for i in range(object_count):
                            obj_data = f.read(TilemapFormat.OBJECT_SIZE)
                            if len(obj_data) != TilemapFormat.OBJECT_SIZE:
                                print(f"Warning: Truncated object {i}")
                                break
                            otype, subtype, x, y, p1, p2, p3, flags, res = struct.unpack(
                                '<BBHHhhhBB', obj_data
                            )
                            objects.append({
                                'type': otype, 'subtype': subtype,
                                'x': x, 'y': y,
                                'param1': p1, 'param2': p2, 'param3': p3,
                                'flags': flags,
                            })

                result = {
                    'magic': magic,
                    'version': version,
                    'width': width,
                    'height': height,
                    'tile_size': tile_size,
                    'layer_count': layer_count,
                    'layers': layers,
                    'objects': objects,
                }

                obj_str = f", {len(objects)} obj" if objects else ""
                print(f"✓ Tilemap loaded: {filepath} ({width}x{height}, {layer_count} layer(s){obj_str})")
                return result

        except Exception as e:
            print(f"Error loading tilemap: {e}")
            return None

    @staticmethod
    def save(filepath: str, width: int, height: int, layers: List[Dict],
             objects: Optional[List[Dict]] = None) -> bool:
        try:
            if objects is None:
                objects = []

            with open(filepath, 'wb') as f:
                # Header (always v3)
                f.write(TilemapFormat.MAGIC)
                f.write(struct.pack('<HHHHHH',
                    TilemapFormat.VERSION,
                    width, height,
                    TilemapFormat.TILE_SIZE,
                    len(layers),
                    0
                ))

                # Layers
                for layer_idx, layer in enumerate(layers):
                    tile_ids = layer['tile_ids'].astype(np.uint8)
                    attributes = layer['attributes'].astype(np.uint8)
                    if tile_ids.shape != (height, width) or attributes.shape != (height, width):
                        print(f"Error: Layer shape mismatch")
                        return False
                    f.write(tile_ids.tobytes())
                    f.write(attributes.tobytes())

                    # v3: write group_ids after layer 0
                    if layer_idx == 0:
                        group_ids = layer.get('group_ids', None)
                        if group_ids is None:
                            group_ids = np.zeros((height, width), dtype=np.uint8)
                        f.write(group_ids.astype(np.uint8).tobytes())

                # Objects section
                f.write(struct.pack('<H', len(objects)))
                for obj in objects:
                    f.write(struct.pack('<BBHHhhhBB',
                        obj.get('type', 0),
                        obj.get('subtype', 0),
                        obj.get('x', 0),
                        obj.get('y', 0),
                        obj.get('param1', 0),
                        obj.get('param2', 0),
                        obj.get('param3', 0),
                        obj.get('flags', 0),
                        0,  # reserved
                    ))

            obj_str = f", {len(objects)} obj" if objects else ""
            print(f"✓ Tilemap saved: {filepath} ({width}x{height}, {len(layers)} layer(s){obj_str})")
            return True

        except Exception as e:
            print(f"Error saving tilemap: {e}")
            return False

    @staticmethod
    def create_empty(width: int, height: int, layer_count: int = 1) -> Dict:
        layers = []
        for i in range(layer_count):
            layer = {
                'tile_ids': np.zeros((height, width), dtype=np.uint8),
                'attributes': np.zeros((height, width), dtype=np.uint8),
                'group_ids': np.zeros((height, width), dtype=np.uint8),
            }
            layers.append(layer)

        return {
            'magic': TilemapFormat.MAGIC,
            'version': TilemapFormat.VERSION,
            'width': width,
            'height': height,
            'tile_size': TilemapFormat.TILE_SIZE,
            'layer_count': layer_count,
            'layers': layers,
            'objects': [],
        }


class BitmapFontFormat:
    """Handler for BFNT bitmap font files"""

    MAGIC = b"BFNT"
    VERSION = 1
    HEADER_SIZE = 18  # 4 (magic) + 7 * 2 (uint16 fields)

    @staticmethod
    def load(filepath: str) -> Optional[Dict]:
        """
        Load .fnt bitmap font file

        Returns:
            Dict with glyph_height, default_width, line_spacing, flags,
            glyphs (OrderedDict[int, ndarray]) or None on error
        """
        try:
            with open(filepath, 'rb') as f:
                header = f.read(BitmapFontFormat.HEADER_SIZE)
                if len(header) < BitmapFontFormat.HEADER_SIZE:
                    print(f"Error: File too small for header")
                    return None

                magic = header[0:4]
                if magic != BitmapFontFormat.MAGIC:
                    print(f"Error: Invalid magic {magic}")
                    return None

                version, glyph_height, default_width, char_count, flags, line_spacing, reserved = struct.unpack(
                    '<HHHHHHH', header[4:18]
                )
                # reserved is 2 bytes at offset 18

                if version != BitmapFontFormat.VERSION:
                    print(f"Error: Unsupported version {version}")
                    return None

                glyphs = OrderedDict()
                for i in range(char_count):
                    glyph_header = f.read(6)
                    if len(glyph_header) < 6:
                        print(f"Error: Not enough data for glyph {i} header")
                        return None
                    codepoint, glyph_width = struct.unpack('<IH', glyph_header)
                    pixel_count = glyph_height * glyph_width
                    pixel_data = f.read(pixel_count)
                    if len(pixel_data) != pixel_count:
                        print(f"Error: Not enough pixel data for glyph {i}")
                        return None
                    glyph = np.frombuffer(pixel_data, dtype=np.uint8).reshape((glyph_height, glyph_width))
                    glyphs[codepoint] = glyph.copy()

            print(f"✓ Font loaded: {filepath} ({char_count} glyphs, h={glyph_height})")
            return {
                'glyph_height': glyph_height,
                'default_width': default_width,
                'line_spacing': line_spacing,
                'flags': flags,
                'glyphs': glyphs,
            }

        except Exception as e:
            print(f"Error loading font: {e}")
            return None

    @staticmethod
    def save(filepath: str, glyph_height: int, default_width: int,
             glyphs: OrderedDict, line_spacing: int = 1, flags: int = 0) -> bool:
        """
        Save .fnt bitmap font file

        Args:
            filepath: Output path
            glyph_height: Height of all glyphs
            default_width: Default glyph width
            glyphs: OrderedDict mapping codepoint (int) to ndarray (h, w)
            line_spacing: Pixels between lines
            flags: Reserved
        """
        try:
            with open(filepath, 'wb') as f:
                # Header
                f.write(BitmapFontFormat.MAGIC)
                f.write(struct.pack('<HHHHHHH',
                    BitmapFontFormat.VERSION,
                    glyph_height,
                    default_width,
                    len(glyphs),
                    flags,
                    line_spacing,
                    0  # reserved
                ))
                # Glyphs
                for codepoint, glyph in glyphs.items():
                    gh, gw = glyph.shape
                    f.write(struct.pack('<IH', codepoint, gw))
                    f.write(glyph.astype(np.uint8).tobytes())

            print(f"✓ Font saved: {filepath} ({len(glyphs)} glyphs)")
            return True

        except Exception as e:
            print(f"Error saving font: {e}")
            return False
