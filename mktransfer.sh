#!/bin/bash
# Create floppy image with all platform files for transfer to 86Box
# Uses mtools (mcopy, mmd) - no sudo needed!

# ./mktransfer.sh -r   rilegge dal floppy i tempi scritti da PROVA.BAT
if [ "$1" = "-r" ]; then
  if mcopy -n -i platform.img "::TEST.TXT" build/TEST.TXT 2>/dev/null; then
    tr -d '\r' < build/TEST.TXT
  else
    echo "Nessun TEST.TXT sul floppy: esegui prima PROVA in 86Box."
    exit 1
  fi
  exit 0
fi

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

# Copy player sprite (.spr format)
if [ -f assets/player.spr ]; then
  mcopy -i platform.img assets/player.spr "::ASSETS/PLAYER.SPR"
  echo "  ✓ PLAYER.SPR (sprite sheet)"
fi

# Copy enemy sprite (.spr format)
if [ -f assets/nemico01.spr ]; then
  mcopy -i platform.img assets/nemico01.spr "::ASSETS/NEMICO01.SPR"
  echo "  ✓ NEMICO01.SPR (enemy sprite)"
fi

# Copy bitmap font (.fnt format)
if [ -f assets/font.fnt ]; then
  mcopy -i platform.img assets/font.fnt "::ASSETS/FONT.FNT"
  echo "  ✓ FONT.FNT (bitmap font)"
fi

# PROVA.BAT: misure automatiche (GAME -t), tempi in TEST.TXT
printf '@echo off\r\necho Misure in corso: la camera gira da sola per circa mezzo minuto.\r\nGAME -t\r\ntype TEST.TXT\r\n' > build/PROVA.BAT
mcopy -i platform.img build/PROVA.BAT "::PROVA.BAT"
echo "  ✓ PROVA.BAT (misure: scrive TEST.TXT)"
# MISURA.BAT: si gioca normalmente (GAME -m), all'uscita scrive TEST.TXT
printf '@echo off\r\nGAME -m\r\ntype TEST.TXT\r\n' > build/MISURA.BAT
mcopy -i platform.img build/MISURA.BAT "::MISURA.BAT"
echo "  ✓ MISURA.BAT (misure mentre si gioca: scrive TEST.TXT)"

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
echo "3. Boot DOS and run: GAME.EXE  (oppure PROVA per le misure, poi ./mktransfer.sh -r)"
echo

