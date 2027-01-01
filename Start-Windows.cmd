@echo off
cd /d "%~dp0"
py -3 widget.py
if errorlevel 1 pause
