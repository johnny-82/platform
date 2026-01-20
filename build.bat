@echo off
REM Build script for DOS Platformer Engine
REM Turbo C 3.0 - 386 CPU, 286 target, SMALL model
REM Note: Small model has flickering but is stable

echo Compiling DOS Platformer Engine...
echo.

REM Compile with small model
echo Compiling video.c...
tcc -2 -c -w -Isrc src\video.c
if errorlevel 1 goto error

echo Compiling keyboard.c...
tcc -2 -c -w -Isrc src\keyboard.c
if errorlevel 1 goto error

echo Compiling main.c...
tcc -2 -c -w -Isrc src\main.c
if errorlevel 1 goto error

echo Linking...
tcc -2 -w -egame video.obj keyboard.obj main.obj
if errorlevel 1 goto error

echo.
echo ======================================
echo Build successful!
echo Run: game.exe
echo ======================================
goto end

:error
echo Build FAILED!

:end
