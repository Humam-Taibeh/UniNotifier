@echo off
rem UniNotifier - double-click for the everyday things: connect a phone, check, change the password, stop.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\menu.ps1"
