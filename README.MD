# DOS Platformer Engine
## Phase 1.1: VGA Mode 13h Basics

A step-by-step implementation of a platformer game engine for MS-DOS, inspired by Commander Keen and Bio Menace.

### Project Structure

```
dos-platformer/
├── src/              # Source code
│   ├── main.c        # Entry point and demos
│   ├── video.c/h     # VGA video system
│   └── ...
├── build/            # Compiled binaries
├── assets/           # Graphics and data (future)
├── makefile          # Unix/Linux build
├── build.bat         # DOS/DOSBox build script
└── README.md         # This file
```

### Requirements

- **DOSBox** (for emulation/testing)
- **Turbo C 2.0** (installed inside DOSBox) - or Open Watcom
- DOS, Linux, or Windows host (for file management)

### Building with Turbo C 2.0

#### In DOSBox (Recommended)

1. Copy project files to a directory accessible from DOSBox
2. Mount the directory in DOSBox:
   ```
   mount C: /path/to/dos-platformer
   C:
   cd dos-platformer
   ```

3. Run the build script:
   ```
   build.bat
   ```

4. After successful build, run the program:
   ```
   build\game.exe
   ```

#### Manual Compilation (in DOSBox)

If build.bat fails, try compiling manually:

```
REM Compile
tcc -c -ml -v -w src\video.c
tcc -c -ml -v -w src\main.c

REM Link
tlink /v /x video.obj main.obj, game.exe

REM Run
game.exe
```

#### Turbo C Compiler Flags

| Flag | Meaning |
|------|---------|
| `-c` | Compile only (don't link) |
| `-ml` | Large memory model (far code/data) |
| `-v` | Include debug info |
| `-w` | Warnings enabled |
| `/v` (tlink) | Verbose output |
| `/x` (tlink) | Case sensitive linker |

### Compiler Flags Explanation

| Flag | Meaning |
|------|---------|
| `-0` | 8086 processor (for real-mode DOS) |
| `-q` | Quiet mode (minimal output) |
| `-d3` | Debug information |
| `-w4` | Warning level 4 (strict) |
| `-ml` | Large memory model (far code/data pointers) |
| `-fpi87` | 80x87 math coprocessor |

### Current Features (Phase 1.1)

- ✅ Set/restore VGA Mode 13h (320x200, 256 colors)
- ✅ Put pixel on screen
- ✅ Clear screen
- ✅ Draw lines (Bresenham algorithm)
- ✅ Draw rectangles (outline and filled)
- ✅ Palette control (set individual colors)
- ✅ Grayscale palette loader

### Demo Features

The compiled program demonstrates:

1. **Static Pattern**:
   - Horizontal color gradient
   - Line drawing (Bresenham)
   - Rectangle shapes
   - Random noise pattern

2. **Animation**:
   - Lissajous curve pattern
   - Dynamic color cycling
   - Responsive to keypress

### What You'll See

When you run `game.exe`:

1. Screen fills with colored patterns and shapes
2. Press any key to see animated Lissajous curves
3. Press any key again to return to DOS

### Troubleshooting

**Error: "Bad command or filename - tcc"**
- Turbo C is not in PATH or not installed
- In DOSBox, ensure Turbo C is installed (usually C:\TC or C:\BORLAND\TC)
- Add to PATH: `set PATH=C:\TC\BIN;%PATH%`

**Error: "Cannot find maths library"**
- Add `-lm` flag to linker if using math functions
- Already handled in current build.bat

**Error: "Undefined reference to 'sin' or 'cos'"**
- Ensure math library is linked: `tlink /v /x video.obj main.obj, game.exe, , math.lib`

**Error: "Illegal instruction" when running**
- Ensure large memory model (`-ml`) flag was used
- Check you compiled with correct Turbo C flags

**Flickering or color issues**
- This is expected in Phase 1.1 (no double buffering yet)
- Flickering will be eliminated in Phase 2 with double buffering

**Can't find build\game.exe**
- Check build.bat executed without errors
- Ensure src/ directory exists with .c files
- Try running `build.bat` manually and check output
- Check build/ directory was created

### Compiler Compatibility

**This project uses Turbo C 2.0** (classic DOS compiler):
- Simple and reliable
- Widely available
- Perfect for 16-bit real-mode DOS programming

**Also compatible with:**
- Borland C++ 3.1+
- Open Watcom 1.9+ (will require flag changes)

**Not compatible with:**
- DJGPP (32-bit, different memory model)
- Modern MSVC (no 16-bit DOS support in current versions)

### Next Steps (Phase 1.2+)

The plan includes:
- Phase 1.2: More efficient drawing functions
- Phase 1.3: Palette effects (fade in/out)
- Phase 2: Double buffering and sprite system
- Phase 3: Input handling and movement
- Phase 4: Tile system and scrolling
- Phase 5: Adaptive Tile Refresh optimization
- ... and more!

### Performance Notes

Phase 1.1 is unoptimized for demonstration purposes:
- No double buffering (expect flickering)
- No assembly optimizations (slow pixel operations)
- These will be addressed in later phases

### License

Educational project - free to use and modify.

### References

- David Brackeen's VGA Tutorial: http://www.brackeen.com/vga/
- PC Game Programmer's Encyclopedia: https://www.phatcode.net/articles.php?id=247
- Open Watcom Documentation: https://openwatcom.org/
