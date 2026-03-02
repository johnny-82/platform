#!/bin/bash
# Build DOS Platformer Engine
# Target: 8086 CPU (DOS real mode compatible)
# Compiler: Open Watcom C

echo "Building DOS Platformer Engine..."
echo "=================================="
echo ""
echo "Compiler: Open Watcom C"
echo "Target CPU: 8086 (286 compatible)"
echo "Memory Model: Large (-ml)"
echo "Optimization: Time (-ot)"
echo ""

bash -i -c "wcl -I/home/giovanni/watcom/h -ml -0 -ot -s -fe=game.exe src/keyboard.c src/main.c src/video.c src/tilemap.c src/sprite.c src/font.c src/entity.c src/bullet.c src/popup.c"

if [ $? -eq 0 ]; then
    echo ""
    echo "✓ Build successful!"
    echo "✓ Output: game.exe"
    ls -lh game.exe
else
    echo ""
    echo "✗ Build failed!"
    exit 1
fi
