#!/usr/bin/env python3
"""
Generate a simple test tileset (256x256 pixel, 16x16 tiles of 16x16 pixels)
Uses a palette with simple colors:
  - 0: transparent/background
  - 1-7: grass/dirt colors
  - 8: white (platform outline)
  - 255: black (grid/test)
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
    tileset[i] = 20  # Dark gray background

# Tile 0: Empty/transparent (black with grid pattern)
draw_tile(0, 0, 0)  # Black

# Tile 1: Grass/ground (green)
draw_tile(1, 34, 40)  # Green with darker outline

# Tile 2: Dirt (brown)
draw_tile(2, 136, 144)  # Brown

# Tile 3: Stone (gray)
draw_tile(3, 48, 56)  # Gray

# Tile 4: Platform (blue/cyan - for one-way platforms)
draw_tile(4, 51, 55)  # Cyan

# Tile 5: Spikes (red - damage tile)
draw_tile(5, 196, 204)  # Red

# Tile 6: Ladder (yellow)
draw_tile(6, 226, 234)  # Yellow

# Tile 7: Ice (light blue)
draw_tile(7, 103, 111)  # Light blue

# Tile 8-15: Variations/empty
for tile_id in range(8, 16):
    draw_tile(tile_id, 20, 20)  # Dark gray

# Tile 16+: Additional tiles
for tile_id in range(16, 256):
    draw_tile(tile_id, 20, 20)  # All empty/dark

# Write RAW file
with open("assets/tileset.raw", "wb") as f:
    f.write(tileset)

print("✓ Tileset generated: assets/tileset.raw (256x256, 65536 bytes)")
print("  Tile 0: Empty")
print("  Tile 1: Grass (green)")
print("  Tile 2: Dirt (brown)")
print("  Tile 3: Stone (gray)")
print("  Tile 4: Platform (cyan)")
print("  Tile 5: Spikes (red)")
print("  Tile 6: Ladder (yellow)")
print("  Tile 7: Ice (light blue)")
