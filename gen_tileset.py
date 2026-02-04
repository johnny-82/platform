#!/usr/bin/env python3
"""
Generate a simple test tileset (256x256 pixel, 16x16 tiles of 16x16 pixels)
Uses BRIGHT VGA colors so it's always visible regardless of palette
"""

import struct

# Create 256x256 pixel image (65536 bytes)
tileset = bytearray(256 * 256)

# Helper function to draw a filled rectangle
def fill_rect(x, y, w, h, color):
    for row in range(h):
        for col in range(w):
            px = x + col
            py = y + row
            if 0 <= px < 256 and 0 <= py < 256:
                tileset[py * 256 + px] = color

# Helper function to draw a tile (16x16)
def draw_tile(tile_id, color_body, color_outline):
    """Draw a simple tile pattern"""
    tile_x = (tile_id % 16) * 16
    tile_y = (tile_id // 16) * 16

    # Fill body
    fill_rect(tile_x, tile_y, 16, 16, color_body)

    # Draw outline
    for i in range(16):
        tileset[tile_y * 256 + (tile_x + i)] = color_outline  # Top
        tileset[(tile_y + 15) * 256 + (tile_x + i)] = color_outline  # Bottom
        tileset[(tile_y + i) * 256 + tile_x] = color_outline  # Left
        tileset[(tile_y + i) * 256 + (tile_x + 15)] = color_outline  # Right

# Initialize all tiles with dark background
for i in range(256 * 256):
    tileset[i] = 0  # Black background

# Tile 0: Empty (black with no outline)
draw_tile(0, 0, 0)

# Tile 1: Grass/ground (GREEN - color 2)
draw_tile(1, 2, 10)  # Green with brighter outline

# Tile 2: Dirt (BROWN/DARK RED - use color 4 for visibility)
draw_tile(2, 4, 12)  # Red/brown with brighter outline

# Tile 3: Stone (GRAY/WHITE - color 7)
draw_tile(3, 7, 15)  # Gray with white outline

# Tile 4: Platform (CYAN - color 11)
draw_tile(4, 11, 15)  # Cyan with white outline

# Tile 5: Spikes (RED - color 12)
draw_tile(5, 12, 15)  # Bright red with white outline

# Tile 6: Ladder (YELLOW - color 14)
draw_tile(6, 14, 15)  # Yellow with white outline

# Tile 7: Ice (LIGHT BLUE/MAGENTA - color 13)
draw_tile(7, 13, 15)  # Magenta with white outline

# Tile 8-15: Variations/empty (DARK GRAY - color 8)
for tile_id in range(8, 16):
    draw_tile(tile_id, 8, 7)  # Dark gray

# Tile 16+: Additional tiles (all black/empty)
for tile_id in range(16, 256):
    draw_tile(tile_id, 0, 0)  # All empty/black

# Write RAW file
with open("assets/tileset.raw", "wb") as f:
    f.write(tileset)

print("✓ Tileset generated: assets/tileset.raw (256x256, 65536 bytes)")
print("  Tile 0: Empty (black)")
print("  Tile 1: Grass (green)")
print("  Tile 2: Dirt (red/brown)")
print("  Tile 3: Stone (gray)")
print("  Tile 4: Platform (cyan)")
print("  Tile 5: Spikes (red)")
print("  Tile 6: Ladder (yellow)")
print("  Tile 7: Ice (magenta)")
print()
print("Using bright VGA colors (2,4,7,11,12,14,13) for visibility")
