@echo off
setlocal
set "PYTHONIOENCODING=utf-8"
if not defined PROBEFUZZ_PYTHON if exist "D:\anaconda3\envs\pytorch\python.exe" set "PROBEFUZZ_PYTHON=D:\anaconda3\envs\pytorch\python.exe"
if not defined PROBEFUZZ_PYTHON set "PROBEFUZZ_PYTHON=python"
pushd "%~dp0" || exit /b 1
"%PROBEFUZZ_PYTHON%" main.py
set "exitcode=%errorlevel%"
popd
if not "%exitcode%"=="0" (
    echo ProbeFuzz could not start. Check the Python environment and requirements.txt.
    pause
)
exit /b %exitcode%
