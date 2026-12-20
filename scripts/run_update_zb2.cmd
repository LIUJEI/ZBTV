@echo off
cd /d "%~dp0.."
"C:\Users\Administrator\AppData\Local\Python\bin\python.exe" "%~dp0update_zb1.py" --out "ZB2\migu.txt" --url "http://www.52top.com.cn:678/downloads/migu.txt" --push --skip-if-today >> "%~dp0..\update_zb2.log" 2>&1
