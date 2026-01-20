# Makefile for DOS Platformer Engine
# Using Open Watcom C/C++

CC = wcc
CFLAGS = -0 -q -d3 -w4 -fpi87 -ml
LD = wlink
LFLAGS = option quiet

TARGET = build/game.exe
SOURCES = src/main.c src/video.c src/keyboard.c
OBJECTS = $(SOURCES:.c=.obj)

# Default target
all: $(TARGET)

# Link executable
$(TARGET): $(OBJECTS)
	$(LD) $(LFLAGS) name $(TARGET) file {$(OBJECTS)}

# Compile C files
.c.obj:
	$(CC) $(CFLAGS) -fo=$@ $<

# Clean build artifacts
clean:
	@del /q src\*.obj 2>nul
	@del /q build\*.exe 2>nul
	@echo Cleaned.

# Run in DOSBox (if available)
run: $(TARGET)
	dosbox $(TARGET)

.PHONY: all clean run
