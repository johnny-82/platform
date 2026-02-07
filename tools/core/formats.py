"""File format handlers for .raw and .map files"""

import struct
import numpy as np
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
    """Handler for TMAP tilemap files"""

    MAGIC = b"TMAP"
    VERSION = 1
    TILE_SIZE = 16

    @staticmethod
    def load(filepath: str) -> Optional[Dict]:
        """
        Load TMAP file

        Format:
        - Header (16 bytes):
            magic: "TMAP" (4 bytes)
            version: uint16
            width: uint16
            height: uint16
            tile_size: uint16
            layer_count: uint16
            reserved: uint16
        - Layer 0 tile_ids: width * height bytes
        - Layer 0 attributes: width * height bytes
        - (repeat for each layer)

        Args:
            filepath: Path to .map file

        Returns:
            Dict with header, layers, or None if error
        """
        try:
            with open(filepath, 'rb') as f:
                # Read header (16 bytes)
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

                if version != TilemapFormat.VERSION:
                    print(f"Error: Unsupported version {version}")
                    return None

                # Read layers
                layers = []
                for layer_idx in range(layer_count):
                    # Tile IDs
                    tile_ids_data = f.read(width * height)
                    if len(tile_ids_data) != width * height:
                        print(f"Error: Not enough data for layer {layer_idx} tile_ids")
                        return None

                    tile_ids = np.frombuffer(tile_ids_data, dtype=np.uint8).reshape((height, width))

                    # Attributes
                    attr_data = f.read(width * height)
                    if len(attr_data) != width * height:
                        print(f"Error: Not enough data for layer {layer_idx} attributes")
                        return None

                    attributes = np.frombuffer(attr_data, dtype=np.uint8).reshape((height, width))

                    layers.append({
                        'tile_ids': tile_ids,
                        'attributes': attributes
                    })

                result = {
                    'magic': magic,
                    'version': version,
                    'width': width,
                    'height': height,
                    'tile_size': tile_size,
                    'layer_count': layer_count,
                    'layers': layers
                }

                print(f"✓ Tilemap loaded: {filepath} ({width}x{height}, {layer_count} layer(s))")
                return result

        except Exception as e:
            print(f"Error loading tilemap: {e}")
            return None

    @staticmethod
    def save(filepath: str, width: int, height: int, layers: List[Dict]) -> bool:
        """
        Save TMAP file

        Args:
            filepath: Path to output .map file
            width: Map width in tiles
            height: Map height in tiles
            layers: List of dicts with 'tile_ids' and 'attributes' arrays

        Returns:
            True if successful
        """
        try:
            with open(filepath, 'wb') as f:
                # Write header
                f.write(TilemapFormat.MAGIC)
                f.write(struct.pack('<HHHHHH',
                    TilemapFormat.VERSION,
                    width,
                    height,
                    TilemapFormat.TILE_SIZE,
                    len(layers),
                    0  # reserved
                ))

                # Write layers
                for layer in layers:
                    tile_ids = layer['tile_ids'].astype(np.uint8)
                    attributes = layer['attributes'].astype(np.uint8)

                    if tile_ids.shape != (height, width) or attributes.shape != (height, width):
                        print(f"Error: Layer shape mismatch")
                        return False

                    f.write(tile_ids.tobytes())
                    f.write(attributes.tobytes())

            print(f"✓ Tilemap saved: {filepath} ({width}x{height}, {len(layers)} layer(s))")
            return True

        except Exception as e:
            print(f"Error saving tilemap: {e}")
            return False

    @staticmethod
    def create_empty(width: int, height: int, layer_count: int = 1) -> Dict:
        """
        Create empty tilemap data structure

        Args:
            width: Map width in tiles
            height: Map height in tiles
            layer_count: Number of layers (default 1)

        Returns:
            Dict with header and empty layers
        """
        layers = []
        for _ in range(layer_count):
            layers.append({
                'tile_ids': np.zeros((height, width), dtype=np.uint8),
                'attributes': np.zeros((height, width), dtype=np.uint8)
            })

        return {
            'magic': TilemapFormat.MAGIC,
            'version': TilemapFormat.VERSION,
            'width': width,
            'height': height,
            'tile_size': TilemapFormat.TILE_SIZE,
            'layer_count': layer_count,
            'layers': layers
        }
