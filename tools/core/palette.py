"""VGA Palette management (256 colors, 6-bit RGB)"""

import struct
from typing import List, Tuple, Optional


class VGAPalette:
    """Manages 256-color VGA palette with 6-bit RGB values (0-63)"""

    PALETTE_SIZE = 256
    COLOR_SIZE = 3  # RGB bytes
    FILE_SIZE = PALETTE_SIZE * COLOR_SIZE  # 768 bytes
    TRANSPARENCY_INDEX = 0xFF  # Color 255 reserved for sprite transparency
    MAX_VALUE = 63  # 6-bit maximum

    def __init__(self):
        """Initialize palette with default colors (black)"""
        self.colors: List[Tuple[int, int, int]] = [(0, 0, 0)] * self.PALETTE_SIZE
        self.transparency_index = self.TRANSPARENCY_INDEX
        self._load_default_palette()

    def _load_default_palette(self):
        """Load a default VGA palette (mostly black with some bright colors)"""
        # Black background
        self.colors[0] = (0, 0, 0)

        # Standard VGA colors (simplified)
        # Colors 1-15 are standard VGA colors
        standard_colors = [
            (0, 0, 0),      # 0: Black
            (0, 0, 42),     # 1: Dark blue
            (0, 42, 0),     # 2: Dark green
            (0, 42, 42),    # 3: Dark cyan
            (42, 0, 0),     # 4: Dark red
            (42, 0, 42),    # 5: Dark magenta
            (42, 21, 0),    # 6: Brown
            (42, 42, 42),   # 7: Light gray
            (21, 21, 21),   # 8: Dark gray
            (21, 21, 63),   # 9: Light blue
            (21, 63, 21),   # 10: Light green
            (21, 63, 63),   # 11: Light cyan
            (63, 21, 21),   # 12: Light red
            (63, 21, 63),   # 13: Light magenta
            (63, 63, 21),   # 14: Yellow
            (63, 63, 63),   # 15: White
        ]

        for i, color in enumerate(standard_colors):
            if i < self.PALETTE_SIZE:
                self.colors[i] = color

        # Rest remain black
        for i in range(16, self.PALETTE_SIZE):
            self.colors[i] = (0, 0, 0)

    def load_raw(self, filepath: str) -> bool:
        """
        Load palette from .raw file (768 bytes: R0 G0 B0 R1 G1 B1 ...)

        Args:
            filepath: Path to .raw palette file

        Returns:
            True if successful, False otherwise
        """
        try:
            with open(filepath, 'rb') as f:
                data = f.read(self.FILE_SIZE)

            if len(data) != self.FILE_SIZE:
                print(f"Error: Expected {self.FILE_SIZE} bytes, got {len(data)}")
                return False

            # Parse RGB triplets
            for i in range(self.PALETTE_SIZE):
                offset = i * self.COLOR_SIZE
                r = data[offset] & 0x3F  # Clamp to 6-bit
                g = data[offset + 1] & 0x3F
                b = data[offset + 2] & 0x3F
                self.colors[i] = (r, g, b)

            print(f"✓ Palette loaded: {filepath}")
            return True

        except Exception as e:
            print(f"Error loading palette: {e}")
            return False

    def save_raw(self, filepath: str) -> bool:
        """
        Save palette to .raw file (768 bytes: R0 G0 B0 R1 G1 B1 ...)

        Args:
            filepath: Path to output .raw file

        Returns:
            True if successful, False otherwise
        """
        try:
            data = bytearray()

            for r, g, b in self.colors:
                # Ensure 6-bit range
                r = min(max(int(r), 0), self.MAX_VALUE)
                g = min(max(int(g), 0), self.MAX_VALUE)
                b = min(max(int(b), 0), self.MAX_VALUE)
                data.extend([r, g, b])

            with open(filepath, 'wb') as f:
                f.write(data)

            print(f"✓ Palette saved: {filepath}")
            return True

        except Exception as e:
            print(f"Error saving palette: {e}")
            return False

    def set_color(self, index: int, r: int, g: int, b: int) -> bool:
        """
        Set a color in the palette

        Args:
            index: Color index (0-255)
            r, g, b: RGB values (0-63)

        Returns:
            True if successful
        """
        if not (0 <= index < self.PALETTE_SIZE):
            return False

        # Clamp to 6-bit range
        r = min(max(int(r), 0), self.MAX_VALUE)
        g = min(max(int(g), 0), self.MAX_VALUE)
        b = min(max(int(b), 0), self.MAX_VALUE)

        self.colors[index] = (r, g, b)
        return True

    def get_color(self, index: int) -> Optional[Tuple[int, int, int]]:
        """
        Get a color from the palette

        Args:
            index: Color index (0-255)

        Returns:
            RGB tuple (0-63) or None if invalid
        """
        if 0 <= index < self.PALETTE_SIZE:
            return self.colors[index]
        return None

    def get_pygame_color(self, index: int) -> Optional[Tuple[int, int, int]]:
        """
        Get a color scaled for Pygame (0-255 range)

        Args:
            index: Color index (0-255)

        Returns:
            RGB tuple (0-255) for pygame.Surface.fill() or None
        """
        color = self.get_color(index)
        if color is None:
            return None

        # Scale from 6-bit (0-63) to 8-bit (0-255)
        r = (color[0] * 255) // 63 if color[0] > 0 else 0
        g = (color[1] * 255) // 63 if color[1] > 0 else 0
        b = (color[2] * 255) // 63 if color[2] > 0 else 0

        return (r, g, b)

    def to_pygame_palette(self) -> List[Tuple[int, int, int]]:
        """
        Convert entire palette to Pygame format (0-255 per channel)

        Returns:
            List of 256 RGB tuples (0-255 each)
        """
        result = []
        for r, g, b in self.colors:
            pygame_r = (r * 255) // 63 if r > 0 else 0
            pygame_g = (g * 255) // 63 if g > 0 else 0
            pygame_b = (b * 255) // 63 if b > 0 else 0
            result.append((pygame_r, pygame_g, pygame_b))
        return result

    def __repr__(self) -> str:
        return f"VGAPalette(colors={len(self.colors)}, transparent={hex(self.transparency_index)})"
