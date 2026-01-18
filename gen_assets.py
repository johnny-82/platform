#!/usr/bin/env python3
"""
Generate simple bitmap assets for DOS platformer
Creates background.raw and sprite frames
"""

import os

def create_dir_if_needed():
    if not os.path.exists("assets"):
        os.makedirs("assets")
        print("Created assets/ directory")

def generate_background():
    """Generate a simple 320x200 background with gradient and pattern"""
    width, height = 320, 200
    data = bytearray(width * height)

    # Simple gradient background
    for y in range(height):
        for x in range(width):
            # Create a simple checkerboard-like pattern
            if ((x // 16) + (y // 16)) % 2 == 0:
                color = 32 + (y // 8)  # Dark blue gradient
            else:
                color = 48 + (y // 8)  # Light blue gradient

            data[y * width + x] = color & 0xFF

    with open("assets/bg320.raw", "wb") as f:
        f.write(data)
    print(f"Created assets/bg320.raw ({width}x{height})")

def generate_sprite_frames():
    """Generate 4 simple animated sprite frames (32x32 each)"""
    sprite_width, sprite_height = 32, 32
    data = bytearray(sprite_width * sprite_height)

    # Frame 1: Standing
    for y in range(sprite_height):
        for x in range(sprite_width):
            if 8 <= x < 24 and 4 <= y < 12:
                color = 15  # Head - yellow
            elif 6 <= x < 26 and 12 <= y < 20:
                color = 196  # Body - red
            elif 8 <= x < 14 and 20 <= y < 28:
                color = 1  # Left leg - dark
            elif 18 <= x < 24 and 20 <= y < 28:
                color = 1  # Right leg - dark
            else:
                color = 255  # Transparent (color key)

            data[y * sprite_width + x] = color

    with open("assets/spr1.raw", "wb") as f:
        f.write(data)
    print(f"Created assets/spr1.raw ({sprite_width}x{sprite_height})")

    # Frame 2: Walking left leg forward
    data = bytearray(sprite_width * sprite_height)
    for y in range(sprite_height):
        for x in range(sprite_width):
            if 8 <= x < 24 and 4 <= y < 12:
                color = 15  # Head
            elif 6 <= x < 26 and 12 <= y < 20:
                color = 196  # Body
            elif 6 <= x < 12 and 20 <= y < 28:
                color = 1  # Left leg forward
            elif 20 <= x < 26 and 20 <= y < 28:
                color = 1  # Right leg back
            else:
                color = 255

            data[y * sprite_width + x] = color

    with open("assets/spr2.raw", "wb") as f:
        f.write(data)
    print(f"Created assets/spr2.raw ({sprite_width}x{sprite_height})")

    # Frame 3: Both legs forward
    data = bytearray(sprite_width * sprite_height)
    for y in range(sprite_height):
        for x in range(sprite_width):
            if 8 <= x < 24 and 4 <= y < 12:
                color = 15
            elif 6 <= x < 26 and 12 <= y < 20:
                color = 196
            elif 8 <= x < 14 and 20 <= y < 28:
                color = 1
            elif 18 <= x < 24 and 20 <= y < 28:
                color = 1
            else:
                color = 255

            data[y * sprite_width + x] = color

    with open("assets/spr3.raw", "wb") as f:
        f.write(data)
    print(f"Created assets/spr3.raw ({sprite_width}x{sprite_height})")

    # Frame 4: Walking right leg forward
    data = bytearray(sprite_width * sprite_height)
    for y in range(sprite_height):
        for x in range(sprite_width):
            if 8 <= x < 24 and 4 <= y < 12:
                color = 15
            elif 6 <= x < 26 and 12 <= y < 20:
                color = 196
            elif 6 <= x < 12 and 20 <= y < 28:
                color = 1
            elif 20 <= x < 26 and 20 <= y < 28:
                color = 1
            else:
                color = 255

            data[y * sprite_width + x] = color

    with open("assets/spr4.raw", "wb") as f:
        f.write(data)
    print(f"Created assets/spr4.raw ({sprite_width}x{sprite_height})")

if __name__ == "__main__":
    create_dir_if_needed()
    generate_background()
    generate_sprite_frames()
    print("\nAssets generated successfully!")
    print("Files created:")
    print("  - assets/bg320.raw (320x200 background)")
    print("  - assets/spr1.raw through spr4.raw (32x32 sprite frames)")
