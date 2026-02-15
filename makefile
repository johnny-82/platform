# Makefile for DOS Platformer Engine
# Using Open Watcom C/C++

CC = wcc
CFLAGS = -0 -q -d3 -w4 -fpi87 -ml
LD = wlink
LFLAGS = option quiet

TARGET = build/game.exe
SOURCES = src/main.c src/video.c src/keyboard.c src/tilemap.c src/sprite.c src/font.c src/entity.c
OBJECTS = src/main.obj src/video.obj src/keyboard.obj src/tilemap.obj src/sprite.obj src/font.obj src/entity.obj

# Default target
all: $(TARGET)

# Link executable
$(TARGET): $(OBJECTS)
	$(LD) $(LFLAGS) name $(TARGET) file {$(OBJECTS)}

# Compile C files
src/%.obj: src/%.c
	$(CC) $(CFLAGS) -fo=$@ $<

# Clean build artifacts
clean:
	rm -f src/*.obj build/*.exe

# Run in DOSBox (if available)
run: $(TARGET)
	dosbox $(TARGET)

.PHONY: all clean run
