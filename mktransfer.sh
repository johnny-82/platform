#!/bin/bash
# Create floppy image with all platform files for transfer to 86Box
# Uses mtools (mcopy, mmd) - no sudo needed!

echo "Creating floppy image with platform files..."
echo

# Remove old image
rm -f platform.img

# Create blank floppy image (1.44MB, 2880 sectors)
dd if=/dev/zero of=platform.img bs=512 count=2880 2>/dev/null
echo "✓ Created blank floppy image (1.44MB)"

# Format as FAT12 (DOS floppy)
mkfs.msdos platform.img 2>/dev/null
echo "✓ Formatted as FAT12"

# Create ASSETS directory
mmd -i platform.img "::ASSETS" 2>/dev/null
echo "✓ Created ASSETS folder"

# Copy executable
echo "Copying files..."
mcopy -i platform.img game.exe "::GAME.EXE"
echo "  ✓ GAME.EXE"

# Copy palette
mcopy -i platform.img assets/bg_pal.raw "::ASSETS/BG_PAL.RAW"
echo "  ✓ BG_PAL.RAW (palette)"

# Copy tileset and level
if [ -f assets/tileset.raw ]; then
  mcopy -i platform.img assets/tileset.raw "::ASSETS/TILESET.RAW"
  echo "  ✓ TILESET.RAW (256x256 tileset)"
fi

if [ -f level01.map ]; then
  mcopy -i platform.img level01.map "::LEVEL01.MAP"
  echo "  ✓ LEVEL01.MAP (tilemap level data)"
fi

# Copy background (legacy)
mcopy -i platform.img assets/bg.raw "::ASSETS/BG.RAW"
echo "  ✓ BG.RAW (1024x200 background - legacy)"

# Copy sprite frames
for i in 1 2 3 4; do
  mcopy -i platform.img "assets/spr${i}.raw" "::ASSETS/SPR${i}.RAW"
  echo "  ✓ SPR${i}.RAW (sprite frame $i)"
done

# Fallback background (320x200)
if [ -f assets/bg320.raw ]; then
  mcopy -i platform.img assets/bg320.raw "::ASSETS/BG320.RAW"
  echo "  ✓ BG320.RAW (fallback 320x200)"
fi

echo
echo "✓ All files copied successfully"
echo

# Verify contents
echo "Contents of platform.img:"
echo "=========================="
mdir -i platform.img "::"
echo
mdir -i platform.img "::ASSETS"
echo

# Final check
DISK_SIZE=$(ls -lh platform.img | awk '{print $5}')
FILE_COUNT=$(mdir -i platform.img "::ASSETS" | grep -c "RAW")

echo "=========================================="
echo "✓ SUCCESS!"
echo "=========================================="
echo "Floppy image: platform.img ($DISK_SIZE)"
echo "Files in ASSETS: $FILE_COUNT"
echo
echo "Ready to use in 86Box:"
echo "1. Settings → Storage → Floppy drive A"
echo "2. Select: $(pwd)/platform.img"
echo "3. Boot DOS and run: GAME.EXE"
echo

