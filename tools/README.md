# DOS Platformer Asset Editor

A comprehensive Python-Pygame application for creating and editing visual assets for the DOS platformer game.

## Features

✅ **Palette Editor** (Fase 2)
- Edit 256 VGA colors with 6-bit RGB (0-63 per channel)
- Interactive color grid with click selection
- RGB sliders for precise color adjustment
- Load/save palette files (bg_pal.raw)
- Mark transparency color indicator

✅ **Tile Editor** (Fase 3)
- Design 16×16 pixel tiles
- Organize in 256×256 tileset (16×16 grid of 256 tiles)
- Tile picker with visual thumbnails
- Drawing tools: Pencil, Fill, Eyedropper, Eraser
- Load/save tileset files (tileset.raw)
- Color selection with arrow keys (↑/↓)

✅ **Sprite Editor** (Fase 4)
- Create 32×32 pixel sprites with up to 4 animation frames
- Frame management (select, preview, animate)
- Animation preview with adjustable FPS (10 FPS default)
- Drawing tools: Pencil, Fill, Eyedropper, Eraser
- Load/save individual frames (spr1.raw, spr2.raw, etc.)
- Color 255 (0xFF) is transparent mask
- Real-time animation playback

🔧 **In Progress**
- Tilemap Editor (Fase 5)
- UI Polish with keyboard shortcuts (Fase 6)

## Installation

### Requirements
- Python 3.8+
- Pygame 2.0+
- Numpy 1.20+

### Setup
```bash
pip install pygame numpy --break-system-packages
cd /home/giovanni/dosgames/platform
python3 tools/asset_editor.py
```

## Usage

### Keyboard Shortcuts

| Shortcut | Action |
|----------|--------|
| **Palette Tab** |
| Ctrl+S | Save palette (bg_pal.raw) |
| Ctrl+O | Load palette |
| **Tile Tab** |
| Ctrl+S | Save tileset (tileset.raw) |
| Ctrl+O | Load tileset |
| ↑ | Increment color |
| ↓ | Decrement color |
| Delete | Clear tile |
| **Sprite Tab** |
| Ctrl+S | Save current frame (spr#.raw) |
| Ctrl+O | Load current frame |
| ↑ | Increment color |
| ↓ | Decrement color |
| Delete | Clear frame |
| **Global** |
| ESC | Exit application |

### Editor Workflow

#### 1. Palette Design
1. Click "Palette" tab
2. Click colors in grid to select
3. Adjust RGB values with sliders (0-63 each)
4. Press Ctrl+S to save palette

#### 2. Tile Creation
1. Click "Tiles" tab
2. Tileset picker shows all 256 tiles
3. Click a tile to edit (16×16 canvas)
4. Use tools: Pencil, Fill, Eyedropper, Eraser
5. Arrow keys change foreground color
6. Press Ctrl+S to save tileset

#### 3. Sprite Animation
1. Click "Sprites" tab
2. Click frame 1-4 buttons to select frame
3. Draw on 32×32 canvas
4. Color 255 (0xFF) shows as transparent
5. Click "Play" to preview animation
6. Adjust FPS for animation speed
7. Press Ctrl+S to save frame
8. Export all 4 frames as spr1-4.raw

## File Formats

### Palette (.raw)
- **Size**: 768 bytes
- **Format**: 256 colors × 3 bytes (R, G, B)
- **Values**: 0-63 per channel (6-bit VGA)
- **File**: `assets/bg_pal.raw`

### Sprite (.raw)
- **Size**: 1024 bytes (32×32 pixels)
- **Format**: Row-major pixel data
- **Values**: Palette indices 0-255
- **Transparency**: Color 255 (0xFF)
- **Files**: `assets/spr1.raw`, `assets/spr2.raw`, etc.

### Tileset (.raw)
- **Size**: 65536 bytes (256×256 pixels)
- **Layout**: 16×16 grid of 16×16 tiles
- **Format**: Row-major pixel data
- **Values**: Palette indices 0-255
- **File**: `assets/tileset.raw`

### Tilemap (.map)
- **Header**: 16 bytes (TMAP format)
- **Data**: Tile IDs + Attributes per layer
- **Attributes**: SOLID, PLATFORM, DAMAGE, LADDER, etc.
- **File**: `level01.map`

## Implementation Status

```
Phase 1: Core Infrastructure ✅
  └─ VGAPalette, DrawingCanvas, File I/O

Phase 2: Palette Editor ✅
  └─ 256-color editing with RGB sliders

Phase 3: Tile Editor ✅
  └─ 16×16 tile drawing with tileset management

Phase 4: Sprite Editor ✅
  └─ 32×32 sprite with 4-frame animation

Phase 5: Tilemap Editor 🔧
  └─ Level painting with collision attributes

Phase 6: UI Polish 🔧
  └─ Enhanced shortcuts, undo/redo, grid overlay
```

## Architecture

```
tools/
├── asset_editor.py          # Main application (UI & events)
├── core/
│   ├── palette.py           # VGAPalette class
│   ├── canvas.py            # DrawingCanvas base class
│   └── formats.py           # File I/O (RawSprite, Tileset, Tilemap)
└── editors/
    ├── palette_editor.py    # Palette editor UI
    ├── tile_editor.py       # Tile editor UI
    └── sprite_editor.py     # Sprite editor UI
```

## Integration with Game

All exported assets are compatible with the DOS platformer game:

```bash
# After editing assets:
./build.sh          # Recompile game
./mktransfer.sh     # Create floppy image
# Test in 86Box or DOSBox-X
```

## Testing

All components are tested unit-test compatible:
- VGAPalette: Load/save .raw, color management
- DrawingCanvas: Pixel ops, rendering, flood fill
- RawSpriteFormat/RawTilesetFormat: File I/O
- TilemapFormat: TMAP header, layer management
- PaletteEditor/TileEditor/SpriteEditor: Rendering and interaction

## Future Enhancements

- **Tilemap Editor** (Fase 5): Paint maps with visual tile picker
- **Background Editor**: Edit 1024×200 scrolling backgrounds
- **Undo/Redo**: Action history with stack
- **Grid Overlay**: Toggle grid on/off (F5)
- **Zoom Controls**: +/- keys for canvas zoom
- **Import/Export**: PNG import for quick asset creation
- **Animation Timeline**: Visual timeline for sprite animation
- **Tile Organizer**: Rearrange tiles in tileset

## Performance

- **Target**: 60 FPS
- **Current**: Achieving 60 FPS on modest hardware
- **Memory**: Efficient chunked allocation for large buffers
- **Rendering**: Optimized pygame surface blitting

## License

Part of the DOS Platformer project.
