@echo off
cd /d "%~dp0.."
"C:\Users\Administrator\AppData\Local\Python\bin\python.exe" "%~dp0update_migu_live.py" --push --skip-if-today >> "%~dp0..\update_migulive.log" 2>&1
