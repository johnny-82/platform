#!/bin/bash
# Create floppy image with all platform files for transfer to 86Box

echo "Creating floppy image with platform files..."
echo
rm platform.img
# Create blank floppy image
dd if=/dev/zero of=platform.img bs=512 count=2880 2>/dev/null
echo "✓ Created blank floppy image"

# Format as FAT12 (DOS floppy)
mkfs.msdos platform.img
echo "✓ Formatted as FAT12"

# Create mount point
mkdir -p /tmp/floppy_mount

# Mount with losetup and sudo
echo "Mounting floppy..."
LODEV=$(losetup -f)
sudo losetup "$LODEV" platform.img
sleep 1
sudo mount "$LODEV" /tmp/floppy_mount -o loop
sleep 1

# Copy files
echo "✓ Copying files..."
#sudo cp build.bat /tmp/floppy_mount/
#sudo cp upload.bat /tmp/floppy_mount/
#sudo cp -r src /tmp/floppy_mount/
#sudo cp -r assets /tmp/floppy_mount/
#sudo cp README.MD /tmp/floppy_mount/
# Use keyboard.exe (latest build) instead of old build/game.exe
sudo cp keyboard.exe /tmp/floppy_mount/GAME.EXE

echo "✓ Files copied"
echo

# Verify
echo "Files on floppy:"
sudo ls -la /tmp/floppy_mount/
echo

# Unmount
sudo umount /tmp/floppy_mount
sudo losetup -d "$LODEV"
sudo rm -rf /tmp/floppy_mount
echo "✓ Unmounted"

echo
echo "=========================================="
echo "SUCCESS!"
echo "=========================================="
ls -lh platform.img
echo
echo "Floppy image ready: platform.img"
echo "Mount in 86Box as Floppy A:"
echo "1. Settings → Storage → Floppy"
echo "2. Select: platform.img"
echo
