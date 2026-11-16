#!/bin/bash
# Build DOS Platformer Engine
# Target: 8086 CPU (DOS real mode compatible)
# Compiler: Open Watcom C

echo "Building DOS Platformer Engine..."
echo "=================================="
echo ""
echo "Compiler: Open Watcom C"
echo "Target CPU: 80286"
echo "Memory Model: Large (-ml)"
echo "Optimization: Time (-ot)"
echo ""

make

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
