@echo off
REM upload.bat - Copy files from floppy A: to C:\PLATFORM\
REM Run this from A: drive in DOS

echo.
echo ==========================================
echo PLATFORM Upload Script
echo ==========================================
echo.

REM Create directories
if not exist C:\PLATFORM mkdir C:\PLATFORM
if not exist C:\PLATFORM\SRC mkdir C:\PLATFORM\SRC
if not exist C:\PLATFORM\ASSETS mkdir C:\PLATFORM\ASSETS

echo Copying source files...
copy a:\src\*.C C:\PLATFORM\SRC /Y >nul
copy a:\src\*.H C:\PLATFORM\SRC /Y >nul

echo Copying build scripts...
copy a:\BUILD.BAT C:\PLATFORM /Y >nul

echo Copying assets...
copy a:\assets\*.RAW C:\PLATFORM\ASSETS /Y >nul

echo Copying README...
copy a:\README.MD C:\PLATFORM /Y >nul

echo.
echo ==========================================
echo Upload complete!
echo ==========================================
echo.
echo.
echo Compile now? (Y/N)
choice /CYN

if errorlevel 2 goto done
if errorlevel 1 goto compile

:compile
C:
cd \PLATFORM
build.bat
goto done

:done
echo.
echo Done!
