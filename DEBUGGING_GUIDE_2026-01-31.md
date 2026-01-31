# DOS Platformer - Keyboard Timeout Debugging Guide
**Date:** 2026-01-31
**Status:** Working on keyboard timeout mechanism

---

## 🔴 **Problem Analysis**

### Issue 1: Red Box Not Visible (FIXED ✓)
**Root Cause:** Red box was drawn AFTER `flip_buffer()`, so it appeared in the next frame only.

**Solution:** Moved `draw_filled_rect()` call BEFORE `flip_buffer()` in main.c line 157-159.

**How it works:**
1. Draw red box into RAM buffer (if `last_timeout_release >= 0`)
2. Call `flip_buffer()` to copy buffer to video memory
3. Red box is now visible immediately in the current frame

**Visual Indicator:**
- Red square at (280, 10) = timeout mechanism released a stuck key
- Should flash red briefly when timeout triggers

---

### Issue 2: Timeout Counter Not Visible
**Problem:** `timeout_call_count` was incremented but not visually displayed.

**Solution Added:** Yellow counter bar at bottom-left (x=10, y=180)
- Bar width increases as `timeout_call_count` increases
- Shows `timeout_call_count / 100` (so bar fills screen at 30,500 calls)
- White border around bar for visibility

**How to Read It:**
- Bar is empty/invisible = timeout function not called (problem!)
- Bar grows slowly = timeout called ~50-100 times per second
- Bar grows quickly = timeout called 1000+ times per second

---

## 🧪 **Test Procedure**

### Required Setup
1. Copy `keyboard.exe` to a DOS testing environment (86Box, DOSBox, real hardware)
2. Set up graphics mode (VGA Mode 13h compatible)
3. Ensure keyboard input works

### Test Steps

#### Step 1: Verify Timeout Function is Called
1. Run `GAME.EXE` (or `keyboard.exe`)
2. **Do NOT press any keys yet**
3. **Watch the bottom-left corner for 5 seconds**
4. Expected: Yellow bar should grow continuously (even with no input)
5. If bar is empty: timeout function is NOT being called

**Result:**
- ✅ If bar grows: `update_keyboard_timeouts()` is being called
- ❌ If bar is empty: Function is never called (linking/visibility issue)

#### Step 2: Test Timeout Release Mechanism
1. Run `GAME.EXE`
2. **Press UP arrow briefly (1-2 times only)**
3. **Release and wait 5 seconds WITHOUT pressing anything**
4. Watch for:
   - Green box (top-center) = UP key is pressed
   - Gray box (top-center) = UP key is released
   - **Red box (280,10) = Timeout forced the release**

**Expected Behavior:**
- Green box appears when UP pressed ✓
- Green box disappears quickly when UP released ✓
- **Red box should flash if key gets stuck**

**Problem Symptoms:**
- Green box stays on for 20 seconds, then disappears = key stuck in BIOS repeat mode
- Red box never appears = timeout not triggering
- Yellow bar not growing = timeout function not called at all

#### Step 3: Check Timeout Call Count
1. Run `GAME.EXE`
2. Press UP briefly
3. **Press ESC to exit**
4. **Check KEYLOG.TXT file**
5. First line should say: `Total INT9 events: XXX, Timeout calls: YYY`

**Expected:**
- `Timeout calls: YYY` should show a large number (5000+)
- If it shows `Timeout calls: 0`, the function is not called

---

## 🔍 **Diagnostic Data**

### What Each Visual Indicator Means

| Indicator | Location | Color | Meaning |
|-----------|----------|-------|---------|
| UP box | (45, 10) | Green/Gray | UP key state |
| DOWN box | (45, 45) | Green/Gray | DOWN key state |
| LEFT box | (10, 45) | Green/Gray | LEFT key state |
| RIGHT box | (80, 45) | Green/Gray | RIGHT key state |
| **Red box** | **(280, 10)** | **Red** | **Timeout released stuck key** |
| **Yellow bar** | **(10, 180)** | **Yellow** | **Timeout call counter** |

---

## 🛠️ **Debug Variables**

### In `keyboard.c`
```c
int timeout_call_count = 0;      /* Incremented in update_keyboard_timeouts() */
int last_timeout_release = -1;   /* Set to scancode when timeout releases key */
```

### Declaration in `keyboard.h`
```c
extern int last_timeout_release;
extern int timeout_call_count;
```

### Usage in `main.c`
```c
/* Visual indicator */
if (last_timeout_release >= 0) {
    draw_filled_rect(280, 10, 10, 10, 4);  /* Red box */
}

/* Counter bar */
int bar_width = (timeout_call_count / 100) % 305;
draw_filled_rect(timeout_bar_x, timeout_bar_y, bar_width, timeout_bar_h, 14);
```

---

## 🎯 **Possible Root Causes**

### If yellow bar is EMPTY (timeout_call_count = 0)
1. **Linking issue** - Variable not properly linked between object files
   - Verify: `keyboard.o` and `main.o` are in same link command
   - Check: `extern int timeout_call_count` in `keyboard.h`

2. **Variable scope issue** - `timeout_call_count` might be static/local
   - Currently: `int timeout_call_count = 0;` (global, should be visible)
   - Fix: Verify it's not accidentally declared as `static`

3. **Function not called** - `update_keyboard_timeouts()` never executed
   - Location: Called in main.c line ~163 (after STI)
   - Check: Verify function is really called by adding print statement

### If yellow bar GROWS but red box doesn't appear
1. **Timeout not triggering** - `last_timeout_release` never set
   - Check: Verify `key_timeout[i]` is being incremented
   - Issue: BIOS repeat might still be sending press events
   - Solution: Verify `disable_keyboard_repeat()` works

2. **Key getting released by keyboard hardware** - Not by our timeout
   - Check: KEYLOG.TXT for RELEASE event timing
   - Diagnosis: If release happens naturally, timeout won't trigger

### If green box stuck for 20 seconds then disappears
1. **BIOS repeat is still active** - `disable_keyboard_repeat()` not working
   - Symptom: Key releases after ~20 seconds (default BIOS repeat timeout)
   - Fix: Verify bit 3 of 0x40:0x97 is set correctly

2. **86Box emulator behavior** - Might auto-release stuck keys
   - Check: If this happens in real hardware too
   - Note: 86Box might simulate natural keyboard timeout

---

## 📝 **Next Steps After Testing**

### If yellow bar works (timeout_call_count increases)
1. ✅ Confirm function is being called
2. ✅ Confirm linking/visibility is OK
3. ⚠️ Debug why red box doesn't appear (even though timeout is running)
4. → Check if `last_timeout_release` is being set (add print in keyboard.c)

### If yellow bar is empty (timeout_call_count = 0)
1. ❌ Confirm function is NOT being called
2. → Add debug print in `update_keyboard_timeouts()`
3. → Verify compile command includes all object files
4. → Consider moving the call location or renaming the function

### If green box is stuck for 20 seconds
1. ❌ BIOS repeat not disabled
2. → Verify memory location 0x40:0x97
3. → Check if bit operations work correctly
4. → Alternative: Use BIOS services to query/set keyboard rate

---

## 💾 **Code Changes Made (2026-01-31)**

### main.c
1. **Line 157-159:** Moved red box drawing BEFORE flip_buffer()
   - Was: After flip (invisible until next frame)
   - Now: Before flip (visible immediately)

2. **Line 161-168:** Added yellow counter bar
   - Shows `timeout_call_count / 100`
   - Grows at bottom-left (10, 180)
   - White border for visibility

3. **Line 70-73:** Added debug print instructions
   - Explains what each visual indicator means

### keyboard.c
- No changes (already had timeout mechanism implemented)

### video.c
- No changes (already had drawing functions)

---

## 🔧 **Build Information**

```
Compiler: Open Watcom C 2.0 beta
Command: wcl -I/home/giovanni/watcom/h -ml -5 -os -s src/keyboard.c src/main.c src/video.c
Output: keyboard.exe (22 KB)
Build Date: 2026-01-31 17:43
Status: ✓ No errors, 1 warning (W124 comparison always true in line 106)
```

---

## 📞 **Support**

If testing shows different results:
1. Document what you see (bar behavior, key states, red box)
2. Check KEYLOG.TXT for call count
3. Note emulator/hardware configuration
4. Compare with expected behavior above

Expected vs. Actual helps identify the root cause quickly.

---

**End of Debugging Guide**
