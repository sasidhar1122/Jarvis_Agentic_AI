
@echo off
title JARVIS Startup

cd /d C:\JARVIS

call venv\Scripts\activate.bat

python main.py

pause
