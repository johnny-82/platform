#!/usr/bin/env python3
"""
Generate a simple test map (64x12 tiles = 1024x192 pixels)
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
tile_ids = []

# Filler rows at top (Y=0-5, mostly empty)
for y in range(6):
    tile_ids.extend([TILE_EMPTY] * WIDTH)

# Higher level (Y=6)
high_row = [TILE_EMPTY] * WIDTH
high_row[50:60] = [TILE_PLATFORM] * 10  # One-way platform
tile_ids.extend(high_row)

# Middle level (Y=7 is empty, so skip)
tile_ids.extend([TILE_EMPTY] * WIDTH)

# Middle level (Y=8)
middle_row = [TILE_EMPTY] * WIDTH
middle_row[30:45] = [TILE_STONE] * 15  # Platform at X=30-45
tile_ids.extend(middle_row)

# Empty row (Y=9)
tile_ids.extend([TILE_EMPTY] * WIDTH)

# Second level (Y=10)
second_row = [TILE_EMPTY] * WIDTH
second_row[10:20] = [TILE_DIRT] * 10  # Platform at X=10-20
tile_ids.extend(second_row)

# Ground level (Y=11, bottom row)
ground_row = [TILE_GRASS] * WIDTH
tile_ids.extend(ground_row)

# Create attributes array (same size as tile IDs) - rows from top (Y=0) to bottom (Y=11)
attributes = []

# Filler row attributes at top (Y=0-5, all empty)
for y in range(6):
    attributes.extend([0] * WIDTH)

# Higher level row (Y=6, one-way platform)
high_attr = [0] * WIDTH
for i in range(50, 60):
    high_attr[i] = TILE_SOLID | TILE_PLATFORM_ATTR
attributes.extend(high_attr)

# Empty row (Y=7)
attributes.extend([0] * WIDTH)

# Middle level row (Y=8)
middle_attr = [0] * WIDTH
for i in range(30, 45):
    middle_attr[i] = TILE_SOLID
attributes.extend(middle_attr)

# Empty row (Y=9)
attributes.extend([0] * WIDTH)

# Second level row (Y=10)
second_attr = [0] * WIDTH
for i in range(10, 20):
    second_attr[i] = TILE_SOLID
attributes.extend(second_attr)

# Bottom row (Y=11, solid ground)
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
