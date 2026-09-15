@echo off
chcp 65001 >nul
title Douyin Video Translator - Windows Desktop App
cd /d "%~dp0.."

if exist "%~dp0..\bin" (
    set "PATH=%~dp0..\bin;%PATH%"
)

call "%~dp0..\Chay-App.bat"
