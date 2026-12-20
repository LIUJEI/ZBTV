@echo off
cd /d "%~dp0.."
"C:\Users\Administrator\AppData\Local\Python\bin\python.exe" "%~dp0update_zb1.py" --push --skip-if-today >> "%~dp0..\update.log" 2>&1
