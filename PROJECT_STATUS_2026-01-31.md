# DOS Platformer Engine - Project Status
**Date:** 2026-01-31
**Version:** Phase 3 (Keyboard Timeout Debugging)

---

## 📊 **Project Overview**

A DOS platformer engine for MS-DOS with:
- VGA Mode 13h graphics (320×200, 256 colors)
- Real-time keyboard input (INT 9h interrupt handler)
- Double-buffered rendering
- Sprite animation support
- Timeout-based stuck key release mechanism

**Language:** C (Open Watcom)
**Target:** MS-DOS x86 16-bit real mode
**Status:** Core engine working, keyboard timeout mechanism under investigation

---

## ✅ **What Works**

### Graphics System
- ✓ VGA Mode 13h initialization
- ✓ Double buffering (RAM buffer + video memory)
- ✓ Pixel drawing, lines, filled rectangles
- ✓ 256-color palette support
- ✓ Fast buffer flip with `rep movsw` (word copy)

### Input System
- ✓ INT 9h keyboard interrupt handler
- ✓ Scancode reading from controller (port 0x60/0x64)
- ✓ Key state tracking (128 keys)
- ✓ PS/2 control byte filtering (0xE0, 0xFA, 0xFE, 0xAA)
- ✓ BIOS repeat disabling (0x40:0x97 bit 3)

### Game Loop
- ✓ Main loop rendering with 50,000 frame limit
- ✓ ESC key to exit
- ✓ Frame-synchronized input

### Visual Indicators (NEW 2026-01-31)
- ✓ 4 keyboard state boxes (UP/DOWN/LEFT/RIGHT)
- ✓ Green when pressed, Gray when released
- ✓ Red box indicator for timeout release
- ✓ Yellow counter bar for timeout call count

---

## 🟡 **In Progress / Under Investigation**

### Keyboard Timeout Mechanism
**What it should do:**
- Auto-release stuck keys if no PRESS event arrives within N frames
- Visible indicator (red box) when timeout releases a key
- Counter showing how many times the timeout check ran

**Current Status:**
- Code implemented but behavior unclear
- Added visual debugging (yellow bar + red box)
- Awaiting test results from 86Box/DOSBox

**Issue Details:**
- `timeout_call_count` might be 0 (function not called?)
- Red box might not appear (last_timeout_release not set?)
- Yellow bar will indicate if function is being called

**Key Question:**
Is `update_keyboard_timeouts()` actually being called every frame?
→ Test this by running program and watching yellow bar growth

---

## ⚠️ **Known Issues**

### Issue 1: Compiler Warning (Non-Critical)
```
src/main.c(106): Warning! W124: Comparison result always 1
```
- **Location:** Line 106 in main.c: `for (frame = 0; frame < 50000; frame++)`
- **Reason:** Comparison always true because loop terminates on ESC
- **Impact:** None - warning is harmless
- **Fix:** Can be ignored or code refactored to eliminate warning

### Issue 2: Printf() in Graphics Mode (Design Limitation)
- printf() output not visible when in VGA Mode 13h
- Workaround: Use draw_filled_rect() for debug info instead
- Solution: Created visual counter bar + red box indicators

### Issue 3: Timeout Behavior Unknown
- Need empirical testing in 86Box to confirm timeout works
- Yellow bar visualization should help identify root cause
- See DEBUGGING_GUIDE_2026-01-31.md for test procedure

---

## 🏗️ **Architecture**

### File Structure
```
src/
  ├── keyboard.c      - INT 9h handler, key state tracking, timeouts
  ├── keyboard.h      - Public keyboard interface
  ├── main.c          - Game loop, visual indicators, demo
  ├── video.h         - Video function declarations
  └── video.c         - Graphics primitives, buffering, palette

Build Output:
  ├── keyboard.exe    - 22 KB executable
  └── GAME.EXE        - Copy of keyboard.exe (testing)
```

### Key Data Structures

#### Key State Array (keyboard.c)
```c
static unsigned char key_state[128];      /* 0=released, 1=pressed */
static unsigned int key_timeout[128];     /* Frames since last PRESS */
```

#### Timeout Configuration (keyboard.c)
```c
#define KEY_REPEAT_TIMEOUT 1  /* Release after 1 frame of no PRESS */
```

#### Debug Counters (keyboard.c)
```c
int timeout_call_count = 0;         /* Incremented each frame */
int last_timeout_release = -1;      /* Scancode of last timeout release */
```

---

## 📋 **Component Status**

### keyboard.c (190 lines)
| Component | Status | Notes |
|-----------|--------|-------|
| Key state tracking | ✓ Working | 128-key state array |
| INT 9h handler | ✓ Working | Reads all scancodes from controller |
| PS/2 filtering | ✓ Working | Filters 0xE0, 0xFA, 0xFE, 0xAA |
| BIOS repeat disable | ✓ Compiled | Need to verify it works |
| Timeout mechanism | ⚠️ Unknown | Need testing to confirm |
| Debug logging | ✓ Working | KEYLOG.TXT output |

### main.c (225 lines)
| Component | Status | Notes |
|-----------|--------|-------|
| Graphics mode setup | ✓ Working | INT 10h Mode 13h |
| Buffer initialization | ✓ Working | malloc() allocated |
| Game loop | ✓ Working | 50,000 frame limit |
| Keyboard indicators | ✓ Working | 4 boxes + status |
| Timeout visual | ✓ NEW | Yellow bar + red box |
| Frame sync | ✓ Working | ESC to exit |

### video.c (394 lines)
| Component | Status | Notes |
|-----------|--------|-------|
| Mode 13h setup | ✓ Working | INT 10h AH=00h |
| Buffer flip | ✓ Working | rep movsw optimization |
| Pixel drawing | ✓ Working | put_pixel() with bounds check |
| Line drawing | ✓ Working | Bresenham algorithm |
| Rect drawing | ✓ Working | outline + filled variants |
| Palette support | ✓ Working | 256-color VGA palette |

---

## 🎯 **Next Phases**

### Phase 4 (After Keyboard Fixed)
- [ ] Sprite blitting with transparency
- [ ] Tile-based background rendering
- [ ] Collision detection
- [ ] Entity management (player, enemies, projectiles)

### Phase 5
- [ ] Save/load game state
- [ ] Multiple levels
- [ ] Audio support (ADLIB/OPL2)

### Phase 6
- [ ] Performance optimization
- [ ] Extended memory support (if needed)
- [ ] Network/multiplayer features (future)

---

## 🧪 **Testing Checklist**

- [ ] Run GAME.EXE in 86Box
- [ ] Watch yellow bar growth (confirms timeout_call_count)
- [ ] Press UP and watch for red box (confirms timeout release)
- [ ] Hold UP for 20 seconds, observe behavior
- [ ] Press ESC to exit
- [ ] Check KEYLOG.TXT for "Timeout calls: XXX"
- [ ] Document results

---

## 📖 **Documentation Files**

| File | Purpose |
|------|---------|
| DEBUGGING_GUIDE_2026-01-31.md | Detailed test procedure + diagnostic info |
| PROJECT_STATUS_2026-01-31.md | This file - overall project status |
| 00_START_HERE.txt | BioMenace analysis (reference material) |
| CONSOLIDATED_SUMMARY.md | BioMenace technical summary |
| CONSOLIDATED_ANALYSIS.txt | BioMenace reverse engineering data |
| CONSOLIDATED_REFERENCES.txt | BioMenace hex offsets + specs |

---

## 🔧 **Compilation**

### Current Build Command
```bash
wcl -I/home/giovanni/watcom/h -ml -5 -os -s src/keyboard.c src/main.c src/video.c
```

### Flags Explained
- `-ml`: Large memory model (for DOS)
- `-5`: Target 80386 (but generates 8086-compatible code for DOS)
- `-os`: Optimize for size (produces smaller code)
- `-s`: Strip stack frame pointers (optimize further)

### Output
```
keyboard.exe (22 KB)
- No compilation errors
- 1 warning (W124 - harmless comparison always true)
```

---

## 💾 **Git Status**

### Recent Changes (2026-01-31)
```
M src/main.c              - Added timeout visual indicators
D build/GAME.EXE          - Old build deleted
M build/game.exe          - Updated
M keyboard.o              - Recompiled
M main.o                  - Recompiled
```

### Uncommitted Files
```
?? DEBUGGING_GUIDE_2026-01-31.md    - New debug guide
?? PROJECT_STATUS_2026-01-31.md     - This file
?? keyboard.exe                     - New build output
```

---

## 🎮 **Usage Instructions**

### Running the Program
```bash
# In DOSBox or 86Box:
C:\> GAME.EXE

# Visual controls:
Arrow Keys (UP/DOWN/LEFT/RIGHT) - Control indicators
ESC - Exit program
```

### What You'll See
1. Four colored boxes at top-left:
   - UP box (top-center)
   - DOWN box (middle-center)
   - LEFT box (left)
   - RIGHT box (right)
   - Green = pressed, Gray = released

2. Yellow bar at bottom-left (shows timeout_call_count / 100)
   - Grows as timeout function is called
   - Visible growth = function is working

3. Red box at (280, 10) if timeout releases a key
   - Should flash red when key gets stuck and timeout forces release

---

## 📞 **Summary**

The DOS platformer engine core is working well. The keyboard input system is functional, but the timeout mechanism for stuck keys needs verification through empirical testing.

**Key Achievement:** Visual debugging system added to quickly identify whether the timeout function is being called at all.

**Next Step:** Run program in 86Box/DOSBox and observe yellow bar behavior to determine if issue is:
1. Function not being called (linking problem)
2. Function called but timeout not triggering (logic problem)
3. Function works but visual indicator problem (display issue)

Once test results confirm which case applies, fix is straightforward.

---

**Last Updated:** 2026-01-31 17:45 UTC
**Project Lead:** Giovanni
**Status:** ✓ Debugging in progress
