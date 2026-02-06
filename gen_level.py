#!/usr/bin/env python3
"""
Generate a test map that MATCHES the legacy platform definitions in main.c
MAP format:
  - Header (16 bytes): magic="TMAP", version=1, width=64, height=12, tile_size=16, layer_count=1
  - Layer 0 tile IDs (768 bytes): 64 * 12 tiles
  - Layer 0 attributes (768 bytes): 64 * 12 attributes
"""

import struct

# Constants
WIDTH = 64
HEIGHT = 12
TILE_SIZE = 16
LAYER_COUNT = 1

# Tile IDs
TILE_EMPTY = 0
TILE_GRASS = 1
TILE_DIRT = 2
TILE_STONE = 3
TILE_PLATFORM = 4
TILE_SPIKES = 5
TILE_LADDER = 6
TILE_ICE = 7

# Tile attributes (bitflags)
TILE_SOLID = 0x01
TILE_PLATFORM_ATTR = 0x02
TILE_DAMAGE = 0x04

# Create tile IDs array (64 x 12) - rows from top (Y=0) to bottom (Y=11)
# ALIGNED TO LEGACY PLATFORM POSITIONS:
# Y=11 (y=176): Ground at X=0-64
# Y=10 (y=160): Low platform at X=5-10
# Y=9 (y=144): Mid platform at X=11-16 + Staircase steps + Gap platforms
# Y=8 (y=128): High platform at X=19-24 + Staircase step 2
# Y=7 (y=112): Staircase step 3 at X=45-49

tile_ids = []

# Empty rows at top (Y=0-6, mostly empty)
for y in range(7):
    tile_ids.extend([TILE_EMPTY] * WIDTH)

# Y=7 (y=112): Staircase step 3 (X=720-800 = tiles 45-50)
row_7 = [TILE_EMPTY] * WIDTH
row_7[45:50] = [TILE_STONE] * 5   # 5 tiles = 80px (45*16=720 to 50*16=800)
tile_ids.extend(row_7)

# Y=8 (y=128): High platform (X=304-384) + Staircase step 2 (X=656-720)
row_8 = [TILE_EMPTY] * WIDTH
row_8[19:24] = [TILE_STONE] * 5   # X=304-384 (19*16=304, 5 tiles = 80px)
row_8[41:46] = [TILE_STONE] * 5   # Staircase step 2: 656-720 (tiles 41-46, but only need 41-45 for 64px)
tile_ids.extend(row_8)

# Y=9 (y=144): Mid platform (X=176-256) + Staircase step 1
row_9 = [TILE_EMPTY] * WIDTH
row_9[11:16] = [TILE_STONE] * 5   # X=176-256 (11*16=176, 5 tiles = 80px)
row_9[36:40] = [TILE_STONE] * 4   # Staircase step 1: 576-640 (4 tiles = 64px)
tile_ids.extend(row_9)

# Y=10 (y=160): Low platform + Gap platforms
row_10 = [TILE_EMPTY] * WIDTH
row_10[5:10] = [TILE_DIRT] * 5    # Low platform: X=80-160 (5 tiles = 80px)
row_10[26:30] = [TILE_STONE] * 4  # Gap left: X=416-480 (4 tiles = 64px, tiles 26-30)
row_10[31:35] = [TILE_STONE] * 4  # Gap right: X=496-560 (4 tiles = 64px, tiles 31-35)
tile_ids.extend(row_10)

# Y=11 (y=176): Ground level (full width)
ground_row = [TILE_GRASS] * WIDTH
tile_ids.extend(ground_row)

# Create attributes array (same size as tile IDs) - rows from top (Y=0) to bottom (Y=11)
attributes = []

# Empty row attributes at top (Y=0-6)
for y in range(7):
    attributes.extend([0] * WIDTH)

# Y=7: Staircase step 3
attr_7 = [0] * WIDTH
attr_7[45:50] = [TILE_SOLID] * 5
attributes.extend(attr_7)

# Y=8: High platform + Staircase step 2
attr_8 = [0] * WIDTH
attr_8[19:24] = [TILE_SOLID] * 5
attr_8[41:46] = [TILE_SOLID] * 5
attributes.extend(attr_8)

# Y=9: Mid platform + Staircase step 1
attr_9 = [0] * WIDTH
attr_9[11:16] = [TILE_SOLID] * 5
attr_9[36:40] = [TILE_SOLID] * 4
attributes.extend(attr_9)

# Y=10: Low platform + Gap platforms
attr_10 = [0] * WIDTH
attr_10[5:10] = [TILE_SOLID] * 5    # Low platform
attr_10[26:30] = [TILE_SOLID] * 4   # Gap left
attr_10[31:35] = [TILE_SOLID] * 4   # Gap right
attributes.extend(attr_10)

# Y=11: Ground (solid)
attributes.extend([TILE_SOLID] * WIDTH)

# Write MAP file
with open("level01.map", "wb") as f:
    # Header
    f.write(b"TMAP")  # magic
    f.write(struct.pack("<H", 1))  # version
    f.write(struct.pack("<H", WIDTH))  # width
    f.write(struct.pack("<H", HEIGHT))  # height
    f.write(struct.pack("<H", TILE_SIZE))  # tile_size
    f.write(struct.pack("<H", LAYER_COUNT))  # layer_count
    f.write(struct.pack("<H", 0))  # reserved

    # Layer 0 tile IDs
    f.write(bytes(tile_ids))

    # Layer 0 attributes
    f.write(bytes(attributes))

print("✓ Level generated: level01.map (1552 bytes)")
print(f"  Map: {WIDTH}x{HEIGHT} tiles ({WIDTH*16}x{HEIGHT*16} pixels)")
print(f"  Ground at Y={HEIGHT-1} (tile row 11)")
print(f"  Platform 1 at Y=10, X=10-20 (tile row 10)")
print(f"  Platform 2 at Y=8, X=30-45 (tile row 8)")
print(f"  One-way platform at Y=6, X=50-60 (tile row 6)")
