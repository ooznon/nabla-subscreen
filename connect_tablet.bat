@echo off
rem Lets every USB device that allowed this PC open the subscreen through the cable.
rem Keeps running, so unplugging and plugging in again is fine. "once" = a single pass.
title NABLA Subscreen USB link
pushd "%~dp0android-tools\pt\platform-tools" || (echo android-tools folder is missing & pause & exit /b 1)
.\adb.exe start-server >nul 2>&1
:loop
if not "%1"=="once" cls
echo NABLA Subscreen USB link - keep this window open while you play
echo.
set FOUND=
for /f "skip=1 tokens=1,2" %%a in ('.\adb.exe devices') do call :device %%a %%b
if not defined FOUND echo No device yet. Plug in the tablet and turn on USB debugging.
if "%1"=="once" popd & exit /b
ping -n 4 127.0.0.1 >nul
goto loop

:device
set FOUND=1
setlocal enabledelayedexpansion
set NAME=%1
if "%2"=="unauthorized" echo %1: look at its screen and tap Allow & exit /b
if not "%2"=="device" echo %1: %2, try unplugging it and plugging it in again & exit /b
for /f "delims=" %%m in ('.\adb.exe -s %1 shell getprop ro.product.model') do set NAME=%%m
.\adb.exe -s %1 reverse tcp:5730 tcp:5730 >nul 2>&1 && (echo !NAME!: connected, open NABLA Subscreen on it) || echo !NAME!: could not link, try another USB port
exit /b
