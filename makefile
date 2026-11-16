# Platform per DOS (286) - Open Watcom
#
#   make        compila game.exe
#   make test   banco di prova del modulo video su Linux (VGA emulata)
#   make clean

WATCOM ?= $(HOME)/watcom
export WATCOM
export INCLUDE := $(WATCOM)/h
export PATH := $(WATCOM)/binl64:$(WATCOM)/binl:$(PATH)

# -ml modello large, -2 istruzioni 286, -ot ottimizza per la velocità,
# -s niente controllo dello stack (ci sono gestori di interrupt)
CFLAGS = -q -ml -2 -ot -s -w3 -zq -fr=build/

MODS = main video keyboard tilemap sprite font entity bullet popup profiler vx timer
OBJS = $(MODS:%=build/%.obj) build/vxa.obj

all: game.exe

game.exe: $(OBJS)
	wlink option quiet system dos option stack=8192 option map=build/game.map name $@ file { $(OBJS) }

build/%.obj: src/%.c $(wildcard src/*.h)
	@mkdir -p build
	wcc $(CFLAGS) -fo=$@ $<

build/vxa.obj: src/vxa.asm
	@mkdir -p build
	nasm -f obj -o $@ $<

test:
	@mkdir -p build
	gcc -DHOST -Dfar= -D_fmemcpy=memcpy -D_fmemset=memset -funsigned-char \
	    -O1 -g -w -fsanitize=address,undefined \
	    -o build/hosttest host/hosttest.c src/vx.c src/tilemap.c
	./build/hosttest

clean:
	rm -f build/*.obj build/*.err build/*.map build/hosttest build/*.ppm game.exe

.PHONY: all test clean
