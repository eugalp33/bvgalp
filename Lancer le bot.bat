@echo off
title Bot Vinted
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
where py >nul 2>nul
if %errorlevel%==0 (
    py lancer.py
) else (
    python lancer.py
)
if errorlevel 1 (
    echo.
    echo Python n a pas pu se lancer. Verifie qu il est bien installe depuis python.org.
    pause
)
