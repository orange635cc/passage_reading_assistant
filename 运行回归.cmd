@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PAPERS_DIR=%~dp0..\07_演示数据\测试素材"
py -3 -B -m unittest discover -s tests -q
if errorlevel 1 exit /b 1
node --test tests_js/*.test.js
pause
