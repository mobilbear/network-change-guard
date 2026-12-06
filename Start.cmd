@echo off
title Network Change Guard
py -3 -I "%~dp0NetworkChangeGuard.py" %*
if errorlevel 1 pause
