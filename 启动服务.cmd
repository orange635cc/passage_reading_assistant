@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 server.py --data-dir "..\07_演示数据"
pause
