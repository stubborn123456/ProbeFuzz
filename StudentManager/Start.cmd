@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist "bin\StudentManager.exe" call build.cmd
if not exist "bin\StudentManager.exe" (
    echo Build failed. Run build.cmd in a terminal for details.
    pause
    popd
    exit /b 1
)
if /i "%~1"=="--demo" (
    start "" "%CD%\bin\StudentManager.exe" --demo
) else (
    start "" "%CD%\bin\StudentManager.exe"
)
popd
