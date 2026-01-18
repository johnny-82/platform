@echo off
REM upload.bat - Copia i file dal floppy (A:) a C:\PLATFORM\
REM Questo script va messo sul floppy e eseguito in 86Box

echo.
echo ==========================================
echo PLATFORM Upload Script
echo ==========================================
echo.

REM Crea directory se non esistono
if not exist C:\PLATFORM mkdir C:\PLATFORM
if not exist C:\PLATFORM\SRC mkdir C:\PLATFORM\SRC
if not exist C:\PLATFORM\BUILD mkdir C:\PLATFORM\BUILD
if not exist C:\PLATFORM\ASSETS mkdir C:\PLATFORM\ASSETS

echo Copying source files...
copy A:\SRC\*.C C:\PLATFORM\SRC\ /Y
copy A:\SRC\*.H C:\PLATFORM\SRC\ /Y

echo Copying build scripts...
copy A:\BUILD.BAT C:\PLATFORM\ /Y
copy A:\MAKEFILE C:\PLATFORM\ /Y

echo Copying assets...
if exist A:\ASSETS copy A:\ASSETS\*.* C:\PLATFORM\ASSETS\ /Y

echo Copying README...
copy A:\README.MD C:\PLATFORM\ /Y

echo.
echo ==========================================
echo Upload complete!
echo Ready to compile: CD C:\PLATFORM && BUILD.BAT
echo ==========================================
echo.
