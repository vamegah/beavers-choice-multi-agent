@echo off
echo Installing Docker Desktop for Windows...
echo.
echo 1. Downloading Docker Desktop...

REM Download Docker Desktop installer
powershell -Command "Invoke-WebRequest -Uri 'https://desktop.docker.com/win/main/amd64/Docker%%20Desktop%%20Installer.exe' -OutFile 'DockerDesktopInstaller.exe'"

echo.
echo 2. Running Docker Desktop installer...
echo Please follow the installation prompts.
echo After installation, restart your computer.

start /wait DockerDesktopInstaller.exe

echo.
echo 3. After restart, start Docker Desktop and run:
echo    docker --version
echo    docker compose version
echo.
echo 4. Then return here and run:
echo    C:/beavers-choice-paper-company/.venv/Scripts/python.exe setup_full_system.py
echo.
pause